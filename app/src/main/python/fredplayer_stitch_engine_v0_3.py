#!/usr/bin/env python3
from __future__ import annotations

import argparse
import html
import http.server
import json
import socket
import subprocess
import threading
import time
import urllib.request
from pathlib import Path

AV_PATH = "/upnp/dev/4d696e69-8398-5721-0102-0018d56fe425/svc/upnp-org/AVTransport/action"

# ---------- Fast CRC tables ----------

def make_crc8_table():
    tbl=[]
    for i in range(256):
        c=i
        for _ in range(8):
            c=((c<<1)^0x07)&0xff if c&0x80 else (c<<1)&0xff
        tbl.append(c)
    return tbl

def make_crc16_table():
    tbl=[]
    for i in range(256):
        c=i<<8
        for _ in range(8):
            c=((c<<1)^0x8005)&0xffff if c&0x8000 else (c<<1)&0xffff
        tbl.append(c)
    return tbl

CRC8_T=make_crc8_table()
CRC16_T=make_crc16_table()

def crc8(data: bytes) -> int:
    c=0
    for b in data:
        c=CRC8_T[c ^ b]
    return c

def crc16(data: bytes) -> int:
    c=0
    for b in data:
        c=((c<<8)&0xffff) ^ CRC16_T[((c>>8) ^ b)&0xff]
    return c

# ---------- FLAC metadata/header helpers ----------

def u24(b: bytes) -> int:
    return (b[0]<<16)|(b[1]<<8)|b[2]

def parse_metadata(buf: bytes):
    if buf[:4] != b"fLaC":
        raise ValueError("Pas un FLAC natif")
    off=4
    blocks=[]
    si=None
    while True:
        h=buf[off:off+4]
        if len(h)<4:
            raise ValueError("Métadonnées tronquées")
        last=bool(h[0]&0x80)
        typ=h[0]&0x7f
        ln=u24(h[1:4])
        data=buf[off+4:off+4+ln]
        blocks.append((last,typ,data))
        if typ==0:
            if ln!=34:
                raise ValueError("STREAMINFO invalide")
            si=data
        off += 4+ln
        if last:
            break
    if si is None:
        raise ValueError("STREAMINFO manquant")
    return si, blocks, off

def streaminfo_fields(si: bytes):
    x=int.from_bytes(si[10:18],"big")
    return {
        "sample_rate": (x>>44)&0xfffff,
        "channels": ((x>>41)&7)+1,
        "bps": ((x>>36)&0x1f)+1,
        "total": x&0xfffffffff
    }

def coded_decode(data: bytes, pos: int):
    b0=data[pos]
    if b0<0x80:
        return b0,1
    n=0; mask=0x80
    while b0&mask:
        n+=1; mask>>=1
    if n<2 or n>7:
        raise ValueError("Numéro FLAC invalide")
    val=b0 & ((1<<(7-n))-1)
    for i in range(1,n):
        b=data[pos+i]
        if (b&0xc0)!=0x80:
            raise ValueError("Continuation FLAC invalide")
        val=(val<<6)|(b&0x3f)
    return val,n

def coded_encode(v: int) -> bytes:
    if v<0x80:
        return bytes([v])
    for n,bits in ((2,11),(3,16),(4,21),(5,26),(6,31),(7,36)):
        if v<(1<<bits):
            out=[0]*n; x=v
            for i in range(n-1,0,-1):
                out[i]=0x80|(x&0x3f); x>>=6
            prefix=((0xff<<(8-n))&0xff)
            out[0]=prefix | (x & ((1<<(7-n))-1))
            return bytes(out)
    raise ValueError("Numéro d'échantillon trop grand")

def header_info(frame: bytes):
    if len(frame)<8 or frame[0]!=0xff or (frame[1]&0xfe)!=0xf8:
        raise ValueError("Sync FLAC invalide")
    bs_code=frame[2]>>4
    sr_code=frame[2]&0xf
    coded_pos=4
    oldnum,coded_len=coded_decode(frame,coded_pos)
    p=coded_pos+coded_len
    if bs_code==6: p+=1
    elif bs_code==7: p+=2
    if sr_code==12: p+=1
    elif sr_code in (13,14): p+=2
    crc_pos=p
    if crc8(frame[:crc_pos]) != frame[crc_pos]:
        raise ValueError("CRC8 header invalide")
    return {
        "bs_code":bs_code, "coded_pos":coded_pos, "coded_len":coded_len,
        "crc_pos":crc_pos, "oldnum":oldnum
    }

def blocksize(frame: bytes, hi: dict):
    c=hi["bs_code"]
    p=hi["coded_pos"]+hi["coded_len"]
    if c==0: raise ValueError("Blocksize réservé")
    if c==1: return 192
    if 2<=c<=5: return 576*(2**(c-2))
    if c==6: return frame[p]+1
    if c==7: return int.from_bytes(frame[p:p+2],"big")+1
    return 256*(2**(c-8))

def ffprobe_packets(path: Path):
    """Return native FLAC frame boundaries.

    Desktop MP3F keeps using ffprobe because it is fast and already available.
    Android doesn't provide external executables, so the APK falls back to a
    pure-Python frame walk based on each frame's valid header and coded number.
    """
    try:
        cp=subprocess.run([
            "ffprobe","-v","error","-select_streams","a:0",
            "-show_entries","packet=pos,size","-of","json",str(path)
        ],capture_output=True,text=True,check=True)
        data=json.loads(cp.stdout or "{}")
        packets=[(int(p["pos"]),int(p["size"])) for p in data.get("packets",[])
                 if "pos" in p and "size" in p]
        if packets:return packets
    except (FileNotFoundError,OSError,subprocess.SubprocessError,ValueError):
        pass
    return native_flac_packets(path.read_bytes())

def _valid_header_at(raw:bytes,pos:int):
    if pos<0 or pos+8>len(raw) or raw[pos]!=0xff or (raw[pos+1]&0xfe)!=0xf8:
        return None
    try:
        hi=header_info(raw[pos:pos+32])
        bs=blocksize(raw[pos:pos+32],hi)
        if bs<=0:return None
        return hi,bs
    except (ValueError,IndexError):
        return None

def native_flac_packets(raw:bytes):
    """Locate FLAC frames without ffprobe (Android-safe, no re-encoding).

    A candidate must have a valid FLAC header CRC and the exact next coded
    frame/sample number. The continuity test eliminates sync-like byte patterns
    which may occur inside compressed audio payloads.
    """
    _si,_blocks,audio_off=parse_metadata(raw)
    current=audio_off
    current_info=_valid_header_at(raw,current)
    if current_info is None:
        raise RuntimeError("Première frame FLAC introuvable")

    packets=[]
    while current<len(raw)-2:
        hi,bs=current_info
        variable=bool(raw[current+1]&1)
        expected=hi["oldnum"]+(bs if variable else 1)
        search=current+2
        next_pos=None
        next_info=None

        while True:
            candidate=raw.find(b"\xff",search)
            if candidate<0:break
            search=candidate+1
            info=_valid_header_at(raw,candidate)
            if info is None:continue
            chi,_cbs=info
            if bool(raw[candidate+1]&1)!=variable:continue
            if chi["oldnum"]!=expected:continue
            next_pos=candidate
            next_info=info
            break

        if next_pos is None:
            packets.append((current,len(raw)-current))
            break
        packets.append((current,next_pos-current))
        current=next_pos
        current_info=next_info

    return packets

# ---------- Planning pass: fast, no full-frame CRC validation ----------

def analyze(paths):
    sources=[]
    ref=None
    total_samples=0
    final_audio_bytes=0

    print("[1/3] Analyse rapide des pistes...")
    for pstr in paths:
        p=Path(pstr)
        raw=p.read_bytes()
        si,blocks,audio_off=parse_metadata(raw)
        fields=streaminfo_fields(si)
        if ref is None:
            ref=fields
        else:
            for k in ("sample_rate","channels","bps"):
                if fields[k]!=ref[k]:
                    raise RuntimeError(
                        f"Changement de format sur {p.name}: {k}={fields[k]} "
                        f"(référence {ref[k]}). Aucun réencodage n'est autorisé."
                    )

        packets=ffprobe_packets(p)
        if not packets:
            raise RuntimeError(f"Aucune frame trouvée dans {p}")
        frames=[]
        local_samples=0
        global_for_source=total_samples

        for pos,size in packets:
            # Only read the packet bytes already in memory.
            fr=raw[pos:pos+size]
            hi=header_info(fr)
            bs=blocksize(fr,hi)
            newnum=global_for_source+local_samples
            new_len=len(coded_encode(newnum))
            # Rewritten frame length changes only if coded-number byte length changes.
            out_size=size + (new_len-hi["coded_len"])
            frames.append((pos,size,hi,bs,newnum,out_size))
            local_samples += bs
            final_audio_bytes += out_size

        # Trust counted frame samples for continuity.
        total_samples += local_samples
        print(f"  {p.name}: {len(frames)} frames, "
              f"{fields['sample_rate']} Hz / {fields['bps']} bit / {fields['channels']} ch")

        sources.append({
            "path":p, "raw":raw, "si":si, "blocks":blocks,
            "fields":fields, "frames":frames
        })

    # Build metadata now, so final Content-Length is known before stitching starts.
    new_si=bytearray(sources[0]["si"])
    x=int.from_bytes(new_si[10:18],"big")
    upper=x & ~0xfffffffff
    new_si[10:18]=(upper|total_samples).to_bytes(8,"big")
    # Global decoded-audio MD5 deliberately unset (all zeros).
    new_si[18:34]=b"\x00"*16

    non_si=[(typ,data) for _last,typ,data in sources[0]["blocks"] if typ!=0]
    out_blocks=[(0,bytes(new_si))]+non_si
    meta=bytearray(b"fLaC")
    for i,(typ,data) in enumerate(out_blocks):
        meta.append((0x80 if i==len(out_blocks)-1 else 0)|typ)
        meta += len(data).to_bytes(3,"big")
        meta += data

    return {
        "sources":sources, "metadata":bytes(meta),
        "total_samples":total_samples, "sample_rate":ref["sample_rate"],
        "final_size":len(meta)+final_audio_bytes
    }

def rewrite_frame(fr: bytes, hi: dict, newnum: int):
    enc=coded_encode(newnum)
    prefix=bytearray(fr[:hi["coded_pos"]])
    prefix[1] |= 1  # variable-blocking strategy, number = absolute sample number
    header_wo_crc=(bytes(prefix)+enc+
                   fr[hi["coded_pos"]+hi["coded_len"]:hi["crc_pos"]])
    new_header=header_wo_crc+bytes([crc8(header_wo_crc)])
    payload=fr[hi["crc_pos"]+1:-2]
    body=new_header+payload
    return body+crc16(body).to_bytes(2,"big")

class BuildState:
    def __init__(self, dest:Path, final_size:int):
        self.dest=dest
        self.final_size=final_size
        self.written=0
        self.done=False
        self.error=None
        self.cv=threading.Condition()

    def update(self,n):
        with self.cv:
            self.written=n
            self.cv.notify_all()

    def finish(self,error=None):
        with self.cv:
            self.done=True
            self.error=error
            self.cv.notify_all()

def stitch_worker(plan, state:BuildState):
    try:
        print("[2/3] Stitch sans réencodage...")
        with state.dest.open("wb") as out:
            out.write(plan["metadata"])
            out.flush()
            state.update(out.tell())
            for s in plan["sources"]:
                raw=s["raw"]
                for pos,size,hi,bs,newnum,out_size in s["frames"]:
                    fr=raw[pos:pos+size]
                    out.write(rewrite_frame(fr,hi,newnum))
                    # Don't fsync every frame; flush often enough for reader visibility.
                    if out.tell()-state.written >= 512*1024:
                        out.flush()
                        state.update(out.tell())
            out.flush()
            state.update(out.tell())
        state.finish()
        print(f"[OK] Stitch terminé : {state.dest} ({state.written/1024/1024:.1f} MiB)")
    except Exception as e:
        state.finish(e)
        print("[ERREUR stitch]",e)

# ---------- HTTP growing-file server ----------

HTTP_STATE={"build":None}

class GrowingHandler(http.server.BaseHTTPRequestHandler):
    def log_message(self,fmt,*args):
        print("[HTTP]",fmt%args)

    def do_GET(self):
        if self.path.split("?",1)[0]!="/album.flac":
            return self.send_error(404)

        st:BuildState=HTTP_STATE["build"]
        total=st.final_size
        start,end=0,total-1
        partial=False
        rh=self.headers.get("Range")
        if rh and rh.startswith("bytes="):
            partial=True
            a,b=rh[6:].split("-",1)
            if a:start=int(a)
            if b:end=min(int(b),total-1)

        if start>=total:
            return self.send_error(416)

        length=end-start+1
        self.send_response(206 if partial else 200)
        self.send_header("Content-Type","audio/flac")
        self.send_header("Accept-Ranges","bytes")
        self.send_header("Content-Length",str(length))
        if partial:
            self.send_header("Content-Range",f"bytes {start}-{end}/{total}")
        self.end_headers()

        pos=start
        while pos<=end:
            with st.cv:
                while st.written<=pos and not st.done:
                    st.cv.wait(timeout=0.25)
                if st.error:
                    return
                available=min(st.written-1,end)
                if available<pos:
                    return
            take=min(256*1024,available-pos+1)
            with st.dest.open("rb") as f:
                f.seek(pos)
                chunk=f.read(take)
            if not chunk:
                time.sleep(0.02)
                continue
            try:
                self.wfile.write(chunk)
            except Exception:
                return
            pos += len(chunk)

def local_ip_for(target):
    s=socket.socket(socket.AF_INET,socket.SOCK_DGRAM)
    try:
        s.connect((target,5500))
        return s.getsockname()[0]
    finally:
        s.close()

def soap(ca_ip,action,inner):
    url=f"http://{ca_ip}:5500{AV_PATH}"
    env=(
        '<?xml version="1.0" encoding="utf-8"?>'
        '<s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/" '
        's:encodingStyle="http://schemas.xmlsoap.org/soap/encoding/">'
        '<s:Body>'
        f'<u:{action} xmlns:u="urn:schemas-upnp-org:service:AVTransport:1">{inner}</u:{action}>'
        '</s:Body></s:Envelope>'
    ).encode()
    req=urllib.request.Request(url,data=env,method="POST")
    req.add_header("Content-Type",'text/xml; charset="utf-8"')
    req.add_header("SOAPACTION",f'"urn:schemas-upnp-org:service:AVTransport:1#{action}"')
    with urllib.request.urlopen(req,timeout=5) as r:
        return r.read()

def start_ca(ca_ip,media_url,duration):
    sec=int(round(duration))
    h=sec//3600; m=(sec%3600)//60; s=sec%60
    dur=f"{h:02d}:{m:02d}:{s:02d}"
    didl=(
        '<DIDL-Lite xmlns="urn:schemas-upnp-org:metadata-1-0/DIDL-Lite/" '
        'xmlns:dc="http://purl.org/dc/elements/1.1/" '
        'xmlns:upnp="urn:schemas-upnp-org:metadata-1-0/upnp/">'
        '<item id="0" parentID="0" restricted="0">'
        '<upnp:class>object.item.audioItem.musicTrack</upnp:class>'
        '<dc:title>FredPlayer Buffered Stitch Test</dc:title>'
        f'<res duration="{dur}" protocolInfo="http-get:*:audio/flac:*">{html.escape(media_url)}</res>'
        '</item></DIDL-Lite>'
    )
    soap(ca_ip,"SetAVTransportURI",
         "<InstanceID>0</InstanceID>"
         f"<CurrentURI>{html.escape(media_url)}</CurrentURI>"
         f"<CurrentURIMetaData>{html.escape(didl,quote=False)}</CurrentURIMetaData>")
    soap(ca_ip,"Play","<InstanceID>0</InstanceID><Speed>1</Speed>")

def main():
    ap=argparse.ArgumentParser(
        description="FredPlayer FLAC Stitch + Buffer Lab v0.3 — sans réencodage"
    )
    ap.add_argument("files",nargs="+")
    ap.add_argument("-o","--output",default="/tmp/fredplayer_stitched_buffered.flac")
    ap.add_argument("--ca-ip",default="")
    ap.add_argument("--buffer-mib",type=float,default=8.0,
                    help="Quantité à produire avant de lancer le CA (défaut 8 MiB)")
    ap.add_argument("--no-play",action="store_true",
                    help="Construit seulement, sans envoyer au CA1000T")
    args=ap.parse_args()

    if len(args.files)<2:
        raise SystemExit("Donner au moins deux FLAC")

    t0=time.perf_counter()
    plan=analyze(args.files)
    t1=time.perf_counter()
    duration=plan["total_samples"]/plan["sample_rate"]
    print(f"[OK] Durée totale prévue : {duration:.3f} s")
    print(f"[OK] Taille finale connue : {plan['final_size']/1024/1024:.1f} MiB")
    print(f"[Temps] Analyse : {t1-t0:.3f} s")

    dest=Path(args.output)
    st=BuildState(dest,plan["final_size"])
    HTTP_STATE["build"]=st

    server=http.server.ThreadingHTTPServer(("0.0.0.0",0),GrowingHandler)
    port=server.server_address[1]
    threading.Thread(target=server.serve_forever,daemon=True).start()

    builder=threading.Thread(target=stitch_worker,args=(plan,st),daemon=True)
    builder.start()

    if not args.no_play:
        threshold=min(int(args.buffer_mib*1024*1024),plan["final_size"])
        print(f"[3/3] Prébuffer : {threshold/1024/1024:.1f} MiB...")
        with st.cv:
            while st.written<threshold and not st.done:
                st.cv.wait(timeout=0.1)
        if st.error:
            raise SystemExit(f"Stitch échoué : {st.error}")

        pc_ip=local_ip_for(args.ca_ip)
        url=f"http://{pc_ip}:{port}/album.flac?session={int(time.time()*1000)}"
        print(f"[Play] Buffer prêt après {time.perf_counter()-t0:.3f} s")
        print(f"[Play] URL : {url}")
        start_ca(args.ca_ip,url,duration)
        print("[Play] Lecture envoyée au CA1000T.")
        print("Laisse ce terminal ouvert pendant le test.")
        input("Entrée pour arrêter le serveur...\n")
    else:
        builder.join()
        if st.error:
            raise SystemExit(st.error)
        print(f"[Temps] Total : {time.perf_counter()-t0:.3f} s")

    server.shutdown()

if __name__=="__main__":
    main()
