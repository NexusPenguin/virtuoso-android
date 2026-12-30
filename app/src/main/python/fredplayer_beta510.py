#!/usr/bin/env python3
import argparse, urllib.request, urllib.parse, xml.etree.ElementTree as ET, html, time, tempfile, shutil
import threading, http.server, socket, json, re, hashlib, platform, base64
from pathlib import Path
import fredplayer_stitch_engine_v0_3 as stitch

VERSION="Beta5.11"
ANDROID_BUILD="APK_0.965-15"
CA_IP_DEFAULT=""
SERVER_UUID="4d696e69-8398-5721-0101-0018d56fe425"
CONTENT_PATH=f"/upnp/dev/{SERVER_UUID}/svc/upnp-org/ContentDirectory/action"
CONTENT_TYPE="urn:schemas-upnp-org:service:ContentDirectory:1"
MODE_FILE=Path.home()/".fredplayer"/"album_modes.json"
ARTIST_COVER_FILE=Path.home()/".fredplayer"/"artist_covers.json"
ARTIST_THUMB_DIR=Path.home()/".fredplayer"/"cache"/"artist_covers"
UI_PREFS_FILE=Path.home()/".fredplayer"/"ui_prefs.json"
FILTER_PREFS_FILE=Path.home()/".fredplayer"/"filters.json"
UPNP_PREFS_FILE=Path.home()/".fredplayer"/"upnp_prefs.json"
SOURCE_PREFS_FILE=Path.home()/".fredplayer"/"last_music_source.json"
LOCAL_PREFS_FILE=Path.home()/".fredplayer"/"local_library.json"
SMB_PREFS_FILE=Path.home()/".fredplayer"/"smb_library.json"
GAPLESS_CACHE_ROOT=Path.home()/".fredplayer"/"cache"/"gapless"
GAPLESS_TMP_ROOT=Path.home()/".fredplayer"/"tmp"
LYRICS_CACHE_ROOT=Path.home()/".fredplayer"/"cache"/"lyrics"
PLAYLISTS_FILE=Path.home()/".fredplayer"/"playlists.json"
LISTENING_STATS_FILE=Path.home()/".fredplayer"/"listening_stats.json"

STATE={"items":[],"metas":[],"sample_rate":0,"session":None,"generation":0,
       "nav_lock":threading.Lock(),"ca_ip":CA_IP_DEFAULT,"source_ip":CA_IP_DEFAULT,"renderer_ip":CA_IP_DEFAULT,"resume_ahead":120.0,
       "initial_buffer_mib":8.0,"nav_buffer_mib":4.0,
       "cache_dir":None,"cache_lock":threading.Lock(),"cache_events":{},"plan_cache":{},
       "plan_lock":threading.Lock(),"last_logical_index":None,"running":True,
       "mode":"normal","album_id":"","album_title":"","album_artist":"","album_art":"",
       "normal_index":0,"normal_generation":0,"stopped":True,"selected_index":None,
       "artists_root_id":None,"nav_cache":{},"library_lock":threading.RLock(),
       "artist_cover_cache":{},"artist_cover_lock":threading.Lock(),
       "library_update_id":None,"library_refreshing":False,"library_refresh_generation":0,
       "library_refresh_error":"","library_last_refresh":0.0,"library_last_full_refresh":0.0,
       "library_stats_cache":None,"library_stats_scanning":False,"library_stats_progress":{"done":0,"total":0,"phase":"idle"},
       "initial_scan_progress":{"active":False,"albums_done":0,"albums_total":0,"tracks_done":0},
       "albumartist_enrich_running":False,"albumartist_enrich_done":0,"albumartist_enrich_total":0,
       "recent_album_watch":{},"recent_album_lock":threading.RLock(),
       "renderer_name":"Aucun Renderer sélectionné",
       "upnp_servers":[],"upnp_renderers":[],"upnp_last_scan":0.0,
       "upnp_scan_running":False,"upnp_scan_error":"","upnp_scan_lock":threading.Lock(),
       "upnp_selected_server":None,"upnp_selected_renderer":None,
       "active_source_key":"","active_source_name":"Aucune bibliothèque sélectionnée",
       "active_content_control_url":"","active_content_service_type":"","source_generation":0,
       "active_avtransport_control_url":"","active_avtransport_service_type":"urn:schemas-upnp-org:service:AVTransport:1",
       "gapless_prepare_state":"idle","gapless_prepare_started":0.0,
       "gapless_prepare_index":None,"gapless_prepare_error":"","gapless_prepare_token":0,
       "gapless_cache_warming":False,"gapless_cache_ready":False,
       "expected_renderer_uri":"","external_takeover":False,
       "audio_output":"android","audio_engine":"android","source_type":"upnp","local_tree_uri":"","local_tree_name":"",
       "local_scan_running":False,"local_scan_error":"","local_scan_done":0,"local_catalog_ready":False,"local_rescan_pending":False,"local_art_files":{},
       "local_stream_files":{},
       "smb_prefetch_running":False,"smb_prefetch_index":None,"smb_prefetch_error":"",
       "smb_start_running":False,"smb_start_index":None,"smb_start_error":"","smb_start_token":0,
       "smb_scan_running":False,"smb_scan_error":"","smb_scan_done":0,"smb_catalog_ready":False,"smb_name":"","smb_server":"","smb_share":"","smb_folder":"",
       "smb_discovery_running":False,"smb_discovery_error":"","smb_discovery_results":[],"smb_discovery_local_ip":"",
       "vu_analysis_running":False,"vu_analysis_key":"","vu_analysis_error":""}
VIEW={"album_id":"","items":[],"album_title":"","album_artist":"","album_art":"","album_year":"",
      "mode":"normal","loaded":False}

# APK_035 — Playlist interne MP3F, volontairement limitée à la session courante.
PLAYLIST=[]
PLAYLIST_LOCK=threading.RLock()
PLAYLIST_SEQ=0
PLAYLIST_CONTEXT={"id":"","name":"","dirty":False}

# APK_038 — statistiques d'écoute persistantes.
LISTENING_STATS_LOCK=threading.RLock()
LISTENING_STATS={"version":1,"tracks":{}}
LISTENING_TRACKER={"token":None,"key":"","item":None,"duration":0.0,"played":0.0,"last_tick":0.0,"counted":False}

def _listening_stats_load():
    global LISTENING_STATS
    base={"version":1,"tracks":{}}
    try:
        if LISTENING_STATS_FILE.exists():
            raw=json.loads(LISTENING_STATS_FILE.read_text(encoding="utf-8"))
            if isinstance(raw,dict):
                base.update(raw)
                if not isinstance(base.get("tracks"),dict): base["tracks"]={}
    except Exception as e:
        print("[Compteurs] lecture impossible:",repr(e))
    with LISTENING_STATS_LOCK:
        LISTENING_STATS=base
    return base

def _listening_stats_save():
    with LISTENING_STATS_LOCK:
        snap=json.loads(json.dumps(LISTENING_STATS,ensure_ascii=False,default=str))
    LISTENING_STATS_FILE.parent.mkdir(parents=True,exist_ok=True)
    tmp=LISTENING_STATS_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(snap,ensure_ascii=False,indent=2),encoding="utf-8")
    tmp.replace(LISTENING_STATS_FILE)

def _listening_source_key(item=None):
    item=item or {}
    return str(item.get("_playlist_source_key") or STATE.get("active_source_key") or STATE.get("source_type") or "")

def listening_track_key(item):
    item=item or {}
    # URL/chemin + source donnent une identité stable pour les trois familles
    # de sources actuelles. Les métadonnées servent de secours si l'URL manque.
    raw="|".join([
        _listening_source_key(item),
        str(item.get("url") or item.get("path") or ""),
        str(item.get("albumartist") or item.get("artist") or ""),
        str(item.get("album") or ""),
        str(item.get("disc") or ""),
        str(item.get("track") or ""),
        str(item.get("title") or ""),
    ])
    return hashlib.sha1(raw.encode("utf-8","ignore")).hexdigest()

def listening_stats_for_item(item):
    if not item: return {"play_count":0,"last_played":0}
    key=listening_track_key(item)
    with LISTENING_STATS_LOCK:
        row=(LISTENING_STATS.get("tracks") or {}).get(key,{})
        return {"play_count":int(row.get("play_count",0) or 0),"last_played":float(row.get("last_played",0) or 0)}

def _count_listen(item,duration=0.0):
    if not item:return
    key=listening_track_key(item); now=time.time()
    with LISTENING_STATS_LOCK:
        tracks=LISTENING_STATS.setdefault("tracks",{})
        row=tracks.setdefault(key,{})
        row["play_count"]=int(row.get("play_count",0) or 0)+1
        row["last_played"]=now
        row["source_key"]=_listening_source_key(item)
        row["url"]=str(item.get("url") or item.get("path") or "")
        row["title"]=str(item.get("title") or "")
        row["artist"]=str(item.get("artist") or "")
        row["albumartist"]=str(item.get("albumartist") or item.get("artist") or "")
        row["album"]=str(item.get("album") or "")
        row["genre"]=str(item.get("genre") or "")
        row["disc"]=item.get("disc","")
        row["track"]=item.get("track","")
        row["duration"]=float(duration or item_duration_for_ui(item) or 0)
        row["updated"]=now
        count=row["play_count"]
    try:_listening_stats_save()
    except Exception as e:print("[Compteurs] sauvegarde impossible:",repr(e))
    print(f"[Compteurs] {item.get('title','?')} — écoute #{count}")

def listening_stats_snapshot():
    with LISTENING_STATS_LOCK:
        rows=[]
        for key,row in (LISTENING_STATS.get("tracks") or {}).items():
            d=dict(row);d["key"]=key;rows.append(d)
    rows.sort(key=lambda x:(-int(x.get("play_count",0) or 0),-float(x.get("last_played",0) or 0),str(x.get("title","")).casefold()))
    return {"version":1,"tracks":rows,"count":len(rows)}

def listening_stats_monitor():
    """Compte une écoute réelle, pas un simple clic.

    Une piste est comptée après 30 s réellement en PLAYING. Pour une piste de
    moins de 30 s, le seuil est placé à environ une seconde de sa fin. Le temps
    en pause ne compte pas et un seek immédiat ne gonfle donc pas le compteur.
    """
    tr=LISTENING_TRACKER
    while STATE.get("running"):
        try:
            if STATE.get("stopped") or not STATE.get("items"):
                tr.update({"token":None,"key":"","item":None,"duration":0.0,"played":0.0,"last_tick":time.monotonic(),"counted":False})
                time.sleep(.75);continue
            gi=current_logical_index()
            if not (0<=gi<len(STATE.get("items") or [])):
                time.sleep(.75);continue
            item=STATE["items"][gi]
            token=(STATE.get("mode"), int(STATE.get("generation",0) or 0), int(STATE.get("normal_generation",0) or 0), gi, int(item.get("_playlist_id",0) or 0))
            nowm=time.monotonic()
            if token!=tr.get("token"):
                try:dur=logical_position()[2]
                except Exception:dur=item_duration_for_ui(item)
                tr.update({"token":token,"key":listening_track_key(item),"item":item,"duration":float(dur or 0),"played":0.0,"last_tick":nowm,"counted":False})
            dt=max(0.0,min(2.0,nowm-float(tr.get("last_tick") or nowm)))
            tr["last_tick"]=nowm
            st=(transport_state() or "").upper()
            if st=="PLAYING": tr["played"]=float(tr.get("played",0.0))+dt
            dur=float(tr.get("duration") or 0)
            threshold=30.0 if dur<=0 or dur>=31.0 else max(3.0,dur-1.0)
            if not tr.get("counted") and float(tr.get("played",0.0))>=threshold:
                _count_listen(tr.get("item"),dur)
                tr["counted"]=True
        except Exception as e:
            print("[Compteurs] monitor:",repr(e))
        time.sleep(.75)

def _playlist_store_load():
    base={"version":1,"playlists":[],"automatic_schema":{"reserved":True,"rules":["most_played","least_played","not_played_days","genre"]}}
    try:
        if PLAYLISTS_FILE.exists():
            raw=json.loads(PLAYLISTS_FILE.read_text(encoding="utf-8"))
            if isinstance(raw,dict):
                base.update(raw)
                if not isinstance(base.get("playlists"),list):base["playlists"]=[]
    except Exception as e:
        print("[Playlists] lecture impossible:",repr(e))
    return base

def _playlist_store_save(store):
    PLAYLISTS_FILE.parent.mkdir(parents=True,exist_ok=True)
    tmp=PLAYLISTS_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(store,ensure_ascii=False,indent=2,default=str),encoding="utf-8")
    tmp.replace(PLAYLISTS_FILE)

def playlist_context_snapshot():
    with PLAYLIST_LOCK:
        return {"id":PLAYLIST_CONTEXT.get("id","") or "","name":PLAYLIST_CONTEXT.get("name","") or "","dirty":bool(PLAYLIST_CONTEXT.get("dirty")),"count":len(PLAYLIST)}

def _playlist_touch():
    PLAYLIST_CONTEXT["dirty"]=True

def saved_playlists_snapshot():
    store=_playlist_store_load()
    rows=[]
    for pl in store.get("playlists",[]):
        rows.append({"id":str(pl.get("id","") or ""),"name":str(pl.get("name","") or "Sans nom"),"count":len(pl.get("items",[]) or []),"updated":float(pl.get("updated",0) or 0),"type":pl.get("type","manual")})
    rows.sort(key=lambda x:(x["name"].casefold(),x["id"]))
    return {"playlists":rows,"automatic_reserved":True,"context":playlist_context_snapshot()}

def _serializable_playlist_items():
    with PLAYLIST_LOCK:
        rows=[]
        for item in PLAYLIST:
            d=dict(item);d.pop("_playlist_id",None)
            rows.append(json.loads(json.dumps(d,ensure_ascii=False,default=str)))
        return rows

def save_current_playlist(name=None):
    store=_playlist_store_load(); rows=store.get("playlists",[])
    current_id=str(PLAYLIST_CONTEXT.get("id","") or "")
    current_name=str(PLAYLIST_CONTEXT.get("name","") or "").strip()
    name=(str(name).strip() if name is not None else current_name)
    if not name: raise RuntimeError("Donne un nom à la Playlist")
    if not PLAYLIST: raise RuntimeError("Playlist vide")
    # Un nom ne peut désigner qu'une playlist manuelle.
    clash=next((x for x in rows if str(x.get("name","")).casefold()==name.casefold() and str(x.get("id","") or "")!=current_id),None)
    if clash: raise RuntimeError("Une Playlist de ce nom existe déjà")
    now=time.time(); items=_serializable_playlist_items()
    found=None
    if current_id: found=next((x for x in rows if str(x.get("id","") or "")==current_id),None)
    if found is None:
        current_id=hashlib.sha1(f"{time.time_ns()}|{name}".encode()).hexdigest()[:16]
        found={"id":current_id,"created":now,"type":"manual"};rows.append(found)
    found.update({"name":name,"updated":now,"type":"manual","source_key":_playlist_source_key(),"items":items})
    store["playlists"]=rows;_playlist_store_save(store)
    PLAYLIST_CONTEXT.update({"id":current_id,"name":name,"dirty":False})
    return playlist_context_snapshot()

def load_saved_playlist(playlist_id):
    global PLAYLIST_SEQ
    store=_playlist_store_load(); pl=next((x for x in store.get("playlists",[]) if str(x.get("id","") or "")==str(playlist_id)),None)
    if pl is None: raise RuntimeError("Playlist introuvable")
    if _playlist_gapless_locked(): raise RuntimeError("Gapless ou ordre de lecture ? Il faut choisir bébé !")
    fresh=[]
    with PLAYLIST_LOCK:
        for raw in pl.get("items",[]) or []:
            PLAYLIST_SEQ+=1;it=dict(raw);it["_playlist_id"]=PLAYLIST_SEQ
            fresh.append(it)
        PLAYLIST[:]=fresh
        PLAYLIST_CONTEXT.update({"id":str(pl.get("id","") or ""),"name":str(pl.get("name","") or ""),"dirty":False})
    _sync_active_normal_playlist_queue()
    return playlist_context_snapshot()

def delete_saved_playlist(playlist_id):
    store=_playlist_store_load(); before=len(store.get("playlists",[]))
    store["playlists"]=[x for x in store.get("playlists",[]) if str(x.get("id","") or "")!=str(playlist_id)]
    if len(store["playlists"])==before:return False
    _playlist_store_save(store)
    if str(PLAYLIST_CONTEXT.get("id","") or "")==str(playlist_id):
        PLAYLIST_CONTEXT.update({"id":"","name":"","dirty":bool(PLAYLIST)})
    return True

def rename_saved_playlist(playlist_id,name):
    name=str(name or "").strip()
    if not name:raise RuntimeError("Nom vide")
    store=_playlist_store_load();rows=store.get("playlists",[])
    if any(str(x.get("name","")).casefold()==name.casefold() and str(x.get("id","") or "")!=str(playlist_id) for x in rows):raise RuntimeError("Une Playlist de ce nom existe déjà")
    pl=next((x for x in rows if str(x.get("id","") or "")==str(playlist_id)),None)
    if pl is None:raise RuntimeError("Playlist introuvable")
    pl["name"]=name;pl["updated"]=time.time();_playlist_store_save(store)
    if str(PLAYLIST_CONTEXT.get("id","") or "")==str(playlist_id):PLAYLIST_CONTEXT["name"]=name
    return True


def _playlist_source_key():
    return str(STATE.get("active_source_key") or STATE.get("source_type") or "")

def playlist_snapshot():
    with PLAYLIST_LOCK:
        return [
            {
                "pid":int(x.get("_playlist_id",0)),
                "title":x.get("title","") or "",
                "artist":x.get("artist","") or x.get("albumartist","") or "",
                "album":x.get("album","") or "",
                "art":x.get("art","") or "",
                "duration":item_duration_for_ui(x),
                "source_key":x.get("_playlist_source_key","") or "",
            }
            for x in PLAYLIST
        ]

def playlist_add_from_view(index):
    global PLAYLIST_SEQ
    if not VIEW.get("loaded") or not (0 <= index < len(VIEW.get("items",[]))):
        raise RuntimeError("Piste introuvable")
    it=dict(VIEW["items"][index])
    with PLAYLIST_LOCK:
        PLAYLIST_SEQ+=1
        it["_playlist_id"]=PLAYLIST_SEQ
        it["_playlist_source_key"]=_playlist_source_key()
        it["_playlist_album_id"]=VIEW.get("album_id","")
        it["_playlist_album_art"]=VIEW.get("album_art","")
        PLAYLIST.append(it)
        _playlist_touch()
        return PLAYLIST_SEQ

def _playlist_playback_active():
    return STATE.get("album_id")=="__mp3f_playlist__" and not STATE.get("stopped",True)

def _playlist_gapless_locked():
    return _playlist_playback_active() and STATE.get("mode")=="gapless"

def _sync_active_normal_playlist_queue():
    """Resynchronise la file Normal sans interrompre la piste déjà en cours.

    APK_035 : la Playlist affichée et la file du moteur doivent rester identiques.
    On conserve l'identité de la piste courante, remplace STATE['items'] par
    le nouvel ordre, puis redémarre uniquement le moniteur de fin de piste.
    Aucune commande Play/Stop n'est envoyée au renderer.
    """
    if not _playlist_playback_active() or STATE.get("mode")!="normal":
        return
    if STATE.get('audio_engine')=='virtuoso':
        # The native Java worker owns a snapshot; do not mutate the live queue underneath it.
        return
    try:
        old_index=int(STATE.get("normal_index",0) or 0)
        old_items=list(STATE.get("items") or [])
        current=old_items[old_index] if 0 <= old_index < len(old_items) else None
        current_pid=int((current or {}).get("_playlist_id",0) or 0)
    except Exception:
        current=None; current_pid=0
    if not current_pid:
        return
    with PLAYLIST_LOCK:
        fresh=[dict(x) for x in PLAYLIST]
    new_index=next((i for i,x in enumerate(fresh) if int(x.get("_playlist_id",0) or 0)==current_pid),None)
    if new_index is None:
        # La piste actuellement jouée a été retirée de la Playlist : elle finit
        # normalement, mais on ne réécrit pas la file active sous ses pieds.
        return
    STATE["items"]=fresh
    STATE["metas"]=[None]*len(fresh)
    STATE["normal_index"]=new_index
    STATE["selected_index"]=new_index
    STATE["last_logical_index"]=new_index
    STATE["normal_generation"]+=1
    gen=STATE["normal_generation"]
    print(f"[Playlist] file Normal resynchronisée — piste courante {new_index+1}/{len(fresh)}")
    threading.Thread(target=normal_monitor,args=(gen,new_index),daemon=True).start()

def playlist_remove(pid):
    if _playlist_gapless_locked():
        raise RuntimeError("Gapless ou ordre de lecture ? Il faut choisir bébé !")
    removed=False
    with PLAYLIST_LOCK:
        for i,x in enumerate(PLAYLIST):
            if int(x.get("_playlist_id",0))==int(pid):
                PLAYLIST.pop(i);removed=True;break
    if removed:
        _playlist_touch()
        _sync_active_normal_playlist_queue()
    return removed

def playlist_reorder(order):
    if _playlist_gapless_locked():
        raise RuntimeError("Gapless ou ordre de lecture ? Il faut choisir bébé !")
    order=[int(x) for x in (order or [])]
    with PLAYLIST_LOCK:
        byid={int(x.get("_playlist_id",0)):x for x in PLAYLIST}
        if len(order)!=len(PLAYLIST) or set(order)!=set(byid):
            raise RuntimeError("Ordre de playlist invalide")
        PLAYLIST[:]=[byid[i] for i in order]
        _playlist_touch()
    _sync_active_normal_playlist_queue()

def activate_playlist_for_playback(start_index=0, mode="normal"):
    with PLAYLIST_LOCK:
        items=[dict(x) for x in PLAYLIST]
    if not items:
        raise RuntimeError("Playlist vide")
    if not (0 <= int(start_index) < len(items)):
        raise RuntimeError("Piste de playlist introuvable")
    active=_playlist_source_key()
    sources={str(x.get("_playlist_source_key") or "") for x in items}
    if len(sources)!=1 or active not in sources:
        raise RuntimeError("La Playlist appartient à une autre source. Reviens sur cette source ou recrée la Playlist.")
    hard_stop()
    STATE["album_id"]="__mp3f_playlist__"
    STATE["items"]=items
    STATE["cache_dir"]=prepare_gapless_cache("__mp3f_playlist__",items)
    STATE["gapless_cache_ready"]=False
    STATE["gapless_start_cached"]=False
    STATE["cache_events"]={}
    STATE["plan_cache"]={}
    STATE["metas"]=[None]*len(items)
    STATE["sample_rate"]=0
    STATE["album_title"]=""
    STATE["album_artist"]=""
    STATE["album_art"]=""
    STATE["album_year"]=""
    mode = "gapless" if str(mode)=="gapless" else "normal"
    STATE["mode"]=mode
    STATE["normal_index"]=0
    STATE["selected_index"]=None
    STATE["last_logical_index"]=None
    print(f"[Playlist] lecture de {len(items)} piste(s) — départ piste {int(start_index)+1} — mode {mode}")
    if mode=="gapless":
        STATE["selected_index"]=int(start_index)
        STATE["gapless_prepare_token"]=STATE.get("gapless_prepare_token",0)+1
        STATE["gapless_prepare_state"]="preparing"
        STATE["gapless_prepare_started"]=time.time()
        STATE["gapless_prepare_index"]=int(start_index)
        def _run_playlist_gapless():
            try:start_gapless(int(start_index),False)
            except Cancelled:pass
            except Exception as e:
                STATE["gapless_prepare_state"]="error"
                STATE["gapless_prepare_error"]=str(e)
                print("[Playlist Gapless]",repr(e))
        threading.Thread(target=_run_playlist_gapless,daemon=True).start()
    else:
        start_normal(int(start_index))


def _safe_source_key(raw):
    raw=str(raw or 'source').strip()
    return hashlib.sha1(raw.encode('utf-8','ignore')).hexdigest()[:20]

def active_source_cache_dir():
    key=STATE.get('active_source_key') or ('ca1000t:'+str(STATE.get('source_ip') or STATE.get('ca_ip','')))
    return Path.home()/'.fredplayer'/'cache'/'sources'/_safe_source_key(key)

def active_library_index_file(): return active_source_cache_dir()/'library_index.json'
def active_albumartist_cache_file(): return active_source_cache_dir()/'albumartists.json'
def active_albumyear_cache_file(): return active_source_cache_dir()/'albumyears.json'
def active_albumgenre_cache_file(): return active_source_cache_dir()/'albumgenres.json'
def active_artist_thumb_dir(): return active_source_cache_dir()/'artist_covers'


def active_local_catalog_file(): return active_source_cache_dir()/'local_catalog.json'

def _android_local_bridge():
    try:
        from java import jclass
        return jclass('fr.fredbottaro.ultimateaudio.LocalLibraryBridge')
    except Exception:
        return None


def _android_smb_bridge():
    try:
        from java import jclass
        return jclass('fr.fredbottaro.ultimateaudio.SmbLibraryBridge')
    except Exception:
        return None


def _android_waveform_analyzer():
    try:
        from java import jclass
        return jclass('fr.fredbottaro.ultimateaudio.WaveformAnalyzer')
    except Exception:
        return None


def _vu_cache_dir():
    d=active_source_cache_dir()/'vu_waveforms';d.mkdir(parents=True,exist_ok=True);return d

def _vu_item_key(item):
    raw='vu-env-v2-20hz|'+ '|'.join(str(item.get(k,'')) for k in ('url','uri','size','modified','duration','title'))
    return hashlib.sha1(raw.encode('utf-8','ignore')).hexdigest()

def _vu_cache_file(key): return _vu_cache_dir()/(str(key)+'.json')

def _vu_analysis_source(item):
    uri=str(item.get('uri') or item.get('url') or '').strip();name=str(item.get('file_name') or item.get('title') or 'track.flac')
    if not uri: raise RuntimeError('vu_source_missing')
    if uri.lower().startswith('smb://'):
        key=_stream_key_for_uri(uri);cached=STATE.setdefault('local_stream_files',{}).get(key,'')
        if cached and Path(cached).exists() and Path(cached).stat().st_size>0:return str(cached)
        bridge=_android_smb_bridge()
        if bridge is None:raise RuntimeError('vu_smb_bridge_unavailable')
        path=str(bridge.materializeSmbUrl(uri,name));_register_stream_file(uri,path);return path
    if uri.startswith('content://'):
        key=_stream_key_for_uri(uri);cached=STATE.setdefault('local_stream_files',{}).get(key,'')
        if cached and Path(cached).exists() and Path(cached).stat().st_size>0:return str(cached)
        bridge=_android_local_bridge()
        if bridge is None:raise RuntimeError('vu_local_bridge_unavailable')
        path=str(bridge.materializeContentUri(uri,name));_register_stream_file(uri,path);return path
    if uri.startswith('file://'):return urllib.parse.unquote(urllib.parse.urlparse(uri).path)
    return uri

def _vu_analysis_worker(key,item):
    STATE['vu_analysis_running']=True;STATE['vu_analysis_key']=key;STATE['vu_analysis_error']=''
    try:
        analyzer=_android_waveform_analyzer()
        if analyzer is None:raise RuntimeError('Analyse audio disponible uniquement dans APK Android')
        data=json.loads(str(analyzer.analyzeToJson(_vu_analysis_source(item),20)))
        if not data.get('ok'):raise RuntimeError(data.get('error') or 'Analyse audio impossible')
        data['key']=key;data['title']=item.get('title','');data['cached_at']=time.time()
        _vu_cache_file(key).write_text(json.dumps(data,separators=(',',':')),encoding='utf-8')
        print(f"[VU] enveloppe prête — {item.get('title','')} — {data.get('points',0)} points")
    except Exception as e:
        STATE['vu_analysis_error']=repr(e);print('[VU] analyse impossible:',repr(e))
    finally:STATE['vu_analysis_running']=False

def vu_envelope_snapshot():
    if not STATE.get('items') or STATE.get('stopped'):return {'status':'idle','ready':False}
    try:idx=current_logical_index()
    except Exception:idx=int(STATE.get('normal_index',0) or 0)
    if idx<0 or idx>=len(STATE.get('items',[])):return {'status':'idle','ready':False}
    item=STATE['items'][idx];key=_vu_item_key(item);fp=_vu_cache_file(key)
    if fp.exists():
        try:return {'status':'ready','ready':True,'key':key,'index':idx,**json.loads(fp.read_text(encoding='utf-8'))}
        except Exception:
            try:fp.unlink()
            except Exception:pass
    if STATE.get('vu_analysis_running'):
        return {'status':('analyzing' if STATE.get('vu_analysis_key')==key else 'queued'),'ready':False,'key':key,'index':idx,'error':STATE.get('vu_analysis_error','')}
    STATE['vu_analysis_key']=key;STATE['vu_analysis_error']='';STATE['vu_analysis_running']=True
    threading.Thread(target=_vu_analysis_worker,args=(key,dict(item)),daemon=True,name='MP3F-VU-analysis').start()
    return {'status':'analyzing','ready':False,'key':key,'index':idx}

def smb_discovery_snapshot():
    return {
        "running":bool(STATE.get("smb_discovery_running")),
        "error":STATE.get("smb_discovery_error","") or "",
        "hosts":STATE.get("smb_discovery_results",[]) or [],
        "local_ip":STATE.get("smb_discovery_local_ip","") or "",
    }

def _discover_smb_worker():
    if STATE.get("smb_discovery_running"):
        return
    STATE["smb_discovery_running"]=True
    STATE["smb_discovery_error"]=""
    try:
        bridge=_android_smb_bridge()
        if bridge is None:
            raise RuntimeError("Pont SMB Android indisponible")
        raw=str(bridge.discoverNetworkJson())
        data=json.loads(raw or "{}")
        STATE["smb_discovery_results"]=data.get("hosts") or []
        STATE["smb_discovery_local_ip"]=data.get("local_ip") or ""
        STATE["smb_discovery_error"]=data.get("error") or ""
    except Exception as e:
        STATE["smb_discovery_results"]=[]
        STATE["smb_discovery_error"]=repr(e)
    finally:
        STATE["smb_discovery_running"]=False

def load_smb_prefs():
    try:
        d=json.loads(SMB_PREFS_FILE.read_text(encoding='utf-8'))
        return d if isinstance(d,dict) else {}
    except Exception:
        return {}

def save_smb_prefs(server,share,folder,name,active=True):
    try:
        SMB_PREFS_FILE.parent.mkdir(parents=True,exist_ok=True)
        SMB_PREFS_FILE.write_text(json.dumps({'server':server,'share':share,'folder':folder,'name':name,'active':bool(active)},ensure_ascii=False,indent=2),encoding='utf-8')
    except Exception as e:
        print('[SMB] prefs non écrites:',repr(e))

def active_smb_catalog_file(): return active_source_cache_dir()/'smb_catalog.json'

def activate_smb_catalog(catalog,server,share,folder,name):
    with STATE['library_lock']:
        STATE['source_type']='smb'; STATE['smb_server']=server; STATE['smb_share']=share; STATE['smb_folder']=folder; STATE['smb_name']=name
        STATE['active_source_key']='smb:'+server+'/'+share+'/'+folder; STATE['active_source_name']=name; STATE['smb_catalog_ready']=False
        STATE['nav_cache'].clear(); STATE['local_art_files'].clear(); _build_local_nav(catalog)
        STATE['source_generation']=int(STATE.get('source_generation',0))+1
        STATE['smb_scan_done']=len(catalog.get('tracks') or []); STATE['smb_catalog_ready']=True
        try: active_smb_catalog_file().write_text(json.dumps(catalog,ensure_ascii=False),encoding='utf-8')
        except Exception as e: print('[SMB] cache catalogue non écrit:',repr(e))

def _scan_smb_worker(server,share,folder,name):
    STATE['smb_scan_running']=True; STATE['smb_scan_error']=''
    try:
        bridge=_android_smb_bridge()
        if bridge is None: raise RuntimeError('Pont SMB Android indisponible')
        path=str(bridge.scanSavedConfigToFile())
        catalog=json.loads(Path(path).read_text(encoding='utf-8'))
        print('[Local] SAF résultat :', len(catalog.get('tracks') or []), 'pistes ;', catalog.get('audio_files',0), 'fichiers audio ;', catalog.get('errors',0), 'erreurs')
        if not catalog.get('tracks'):
            try:
                status=json.loads(str(bridge.getScanStatusJson()))
                STATE['local_scan_error']=str(status.get('error') or 'Aucune piste détectée dans le dossier SAF sélectionné')
            except Exception:
                STATE['local_scan_error']='Aucune piste détectée dans le dossier SAF sélectionné'
            print('[Local] indexation vide :', STATE['local_scan_error'])
        activate_smb_catalog(catalog,server,share,folder,name)
        STATE['smb_scan_done']=len(catalog.get('tracks') or [])
    except Exception as e:
        STATE['smb_scan_error']=repr(e); print('[SMB] scan impossible:',repr(e))
    finally:
        STATE['smb_scan_running']=False

def set_smb_library(server,share,folder='',domain='',user='',password='',name=''):
    bridge=_android_smb_bridge()
    if bridge is None: raise RuntimeError('SMB disponible uniquement dans l’APK Android')
    cfg=json.loads(str(bridge.saveConfig(server,share,folder,domain,user,password,name)))
    STATE['source_type']='smb';save_upnp_prefs()
    server=cfg.get('server') or server; share=cfg.get('share') or share; folder=cfg.get('folder') or folder
    name=cfg.get('name') or name or (server+'/'+share)
    lp=load_local_prefs()
    if lp.get('uri'): save_local_prefs(lp.get('uri'),lp.get('name','Bibliothèque locale'),False)
    save_smb_prefs(server,share,folder,name,True)
    STATE['active_source_key']='smb:'+server+'/'+share+'/'+folder; STATE['active_source_name']=name; STATE['source_type']='smb'
    STATE['smb_server']=server; STATE['smb_share']=share; STATE['smb_folder']=folder; STATE['smb_name']=name; STATE['smb_catalog_ready']=False
    _source_choice_save()
    try:
        if active_smb_catalog_file().exists():
            # Affichage immédiat du cache, mais un cache n'est jamais considéré
            # comme une raison de sauter le rafraîchissement réseau.
            activate_smb_catalog(json.loads(active_smb_catalog_file().read_text(encoding='utf-8')),server,share,folder,name)
            if not STATE.get('smb_scan_running'):
                threading.Thread(target=_scan_smb_worker,args=(server,share,folder,name),name='mp3f-smb-select-refresh',daemon=True).start()
            return True
    except Exception as e: print('[SMB] cache invalide:',repr(e))
    STATE['nav_cache'].clear()
    if not STATE.get('smb_scan_running'):
        threading.Thread(target=_scan_smb_worker,args=(server,share,folder,name),name='mp3f-smb-scan',daemon=True).start()
    return True

def restore_smb_library_selection():
    p=load_smb_prefs()
    if not p.get('active') or not p.get('server') or not p.get('share'): return False
    server=p.get('server',''); share=p.get('share',''); folder=p.get('folder',''); name=p.get('name') or (server+'/'+share)
    STATE['active_source_key']='smb:'+server+'/'+share+'/'+folder; STATE['active_source_name']=name; STATE['source_type']='smb'
    STATE['smb_server']=server; STATE['smb_share']=share; STATE['smb_folder']=folder; STATE['smb_name']=name
    try:
        if active_smb_catalog_file().exists():
            # Démarrage rapide : afficher immédiatement le catalogue en cache.
            activate_smb_catalog(json.loads(active_smb_catalog_file().read_text(encoding='utf-8')),server,share,folder,name)
            # APK_025 : puis rafraîchir réellement le partage SMB en arrière-plan.
            # Ainsi le lancement reste instantané, mais le catalogue se remet à jour
            # même si un cache existe déjà.
            if not STATE.get('smb_scan_running'):
                threading.Thread(target=_scan_smb_worker,args=(server,share,folder,name),name='mp3f-smb-startup-refresh',daemon=True).start()
            return True
    except Exception as e: print('[SMB] cache non restauré:',repr(e))
    STATE['nav_cache'].clear(); threading.Thread(target=_scan_smb_worker,args=(server,share,folder,name),name='mp3f-smb-scan',daemon=True).start(); return True

def reactivate_last_smb_library():
    """APK_046 — réactive le dernier partage SMB mémorisé sans demander de
    nouvelle configuration. Le catalogue en cache est affiché immédiatement ; le
    rafraîchissement réseau reste un travail de fond."""
    p=load_smb_prefs()
    if not p.get('server') or not p.get('share'):
        return False
    lp=load_local_prefs()
    if lp.get('uri'):
        save_local_prefs(lp.get('uri'),lp.get('name','Bibliothèque locale'),False)
    save_smb_prefs(p.get('server',''),p.get('share',''),p.get('folder',''),p.get('name') or 'Bibliothèque SMB',True)
    return restore_smb_library_selection()

def smb_snapshot():
    p=load_smb_prefs(); st={'scanning':bool(STATE.get('smb_scan_running')),'error':STATE.get('smb_scan_error',''),'tracks':STATE.get('smb_scan_done',0),'active':STATE.get('source_type')=='smb','ready':bool(STATE.get('smb_catalog_ready')),'server':p.get('server',''),'share':p.get('share',''),'folder':p.get('folder',''),'name':p.get('name','')}
    bridge=_android_smb_bridge()
    if bridge:
        try:
            b=json.loads(str(bridge.getScanStatusJson())); st.update({'scanning':bool(b.get('scanning',st['scanning'])),'audio_seen':b.get('audio_seen',0),'files_seen':b.get('files_seen',0),'current':b.get('current',''),'errors':b.get('errors',0),'reused':b.get('reused',0),'published':b.get('published',0)});
            if b.get('error'): st['error']=b.get('error')
        except Exception: pass
        try:
            cfg=json.loads(str(bridge.getConfigJson()))
            st.update({'user':cfg.get('user',''),'domain':cfg.get('domain',''),'guest':bool(cfg.get('guest',False)),'has_password':bool(cfg.get('has_password',False))})
        except Exception: pass
    return st

def load_local_prefs():
    """Catalogues indépendants, migration transparente du fichier APK_058."""
    try:
        d=json.loads(LOCAL_PREFS_FILE.read_text(encoding='utf-8'))
        if not isinstance(d,dict):return {'libraries':[]}
        if not isinstance(d.get('libraries'),list):
            d['libraries']=[{'uri':d['uri'],'name':d.get('name') or 'Bibliothèque locale'}] if d.get('uri') else []
        d['libraries']=[x for x in d['libraries'] if isinstance(x,dict) and x.get('uri')]
        return d
    except Exception:
        return {'libraries':[]}

def _write_local_prefs(d):
    LOCAL_PREFS_FILE.parent.mkdir(parents=True,exist_ok=True)
    tmp=LOCAL_PREFS_FILE.with_suffix('.tmp')
    tmp.write_text(json.dumps(d,ensure_ascii=False,indent=2),encoding='utf-8')
    tmp.replace(LOCAL_PREFS_FILE)

def save_local_prefs(uri,name,active=True):
    try:
        p=load_local_prefs()
        libraries=p.setdefault('libraries',[])
        existing=next((x for x in libraries if x['uri']==uri),None)
        if existing:existing['name']=name
        else:libraries.append({'uri':uri,'name':name,'show':True,'share':False})
        if active:p.update({'uri':uri,'name':name,'active':True})
        _write_local_prefs(p)
    except Exception as e:print('[Local] prefs non écrites:',repr(e))

def local_libraries():
    p=load_local_prefs()
    active_uri=STATE.get('local_tree_uri') if STATE.get('source_type')=='local' else ''
    result=[]
    for x in p.get('libraries',[]):
        uri=x['uri'];name=x.get('name') or 'Bibliothèque locale'
        result.append({'uri':uri,'name':name,'active':uri==active_uri,'selected':uri==p.get('uri'),'show':x.get('show',True),'share':x.get('share',False)})
    return result

def local_share_state():
    p=load_local_prefs()
    return {'enabled': bool(p.get('upnp_enabled',False)), 'libraries':local_libraries()}

def update_local_sharing(uri,field,value):
    if field not in ('show','share'): raise ValueError('unknown local setting')
    p=load_local_prefs()
    lib=next((x for x in p.get('libraries',[]) if x.get('uri')==uri),None)
    if lib is None:raise ValueError('unknown local library')
    lib[field]=bool(value)
    if field=='share' and value:p['upnp_enabled']=True
    _write_local_prefs(p)
    _sync_virtuoso_server()
    return local_share_state()

def set_local_server(enabled):
    p=load_local_prefs();p['upnp_enabled']=bool(enabled)
    _write_local_prefs(p)
    _sync_virtuoso_server()
    return local_share_state()

def _sync_virtuoso_server():
    try:
        import virtuoso_media_server as ms
        if load_local_prefs().get('upnp_enabled',False):ms.start(__import__(__name__))
        else:ms.stop()
    except Exception as exc:print('[Virtuoso UPnP] changement serveur:',repr(exc))

def remove_local_library(uri):
    p=load_local_prefs();prior=len(p.get('libraries',[]))
    p['libraries']=[x for x in p.get('libraries',[]) if x.get('uri')!=uri]
    if prior==len(p['libraries']):raise ValueError('unknown library')
    if p.get('uri')==uri:
        p['uri']='';p['name']='';p['active']=False
    _write_local_prefs(p)
    # Effacer seulement la référence enregistrée ; ni musique ni fichier cache.
    return local_share_state()

def select_local_library(uri):
    p=load_local_prefs()
    lib=next((x for x in p.get('libraries',[]) if x.get('uri')==uri),None)
    if not lib:raise RuntimeError('Catalogue local inconnu')
    return set_local_library(uri,lib.get('name') or 'Bibliothèque locale')

def _local_art_url(path):
    path=str(path or '')
    if not path:return ''
    key=hashlib.sha1(path.encode('utf-8','ignore')).hexdigest()[:24]
    STATE['local_art_files'][key]=path
    return '/local-art/'+key

def _duration_hms(ms):
    try:sec=max(0,float(ms)/1000.0)
    except Exception:return ''
    h=int(sec//3600);m=int((sec%3600)//60);ss=sec-h*3600-m*60
    return f'{h:02d}:{m:02d}:{ss:06.3f}'

def _tag_people_values(value, fallback=''):
    """Normalise ARTIST/ALBUMARTIST multi-valeur sans casser les anciens caches.
    Le bridge Android fournit désormais aussi des tableaux, mais on accepte encore
    les anciennes chaînes simples et le séparateur interne \x1f.
    """
    vals=[]
    raw=value
    if isinstance(raw,(list,tuple)):
        parts=raw
    elif raw is None:
        parts=[]
    else:
        parts=str(raw).split('\x1f')
    for part in parts:
        v=str(part or '').strip()
        if v and v.casefold() not in {x.casefold() for x in vals}: vals.append(v)
    fb=str(fallback or '').strip()
    if not vals and fb: vals=[fb]
    return vals

def _build_local_nav(catalog):
    tracks=[dict(x) for x in (catalog.get('tracks') or []) if isinstance(x,dict)]
    albums={}
    artist_names={}
    albumartist_names={}
    for t in tracks:
        artists=_tag_people_values(t.get('artists'),t.get('artist') or '(artiste inconnu)')
        albumartists=_tag_people_values(t.get('albumartists'),t.get('albumartist'))
        if not albumartists: albumartists=list(artists)
        if not artists: artists=list(albumartists) or ['(artiste inconnu)']
        artist=artists[0]
        aa=albumartists[0] if albumartists else artist
        album=(t.get('album') or '(sans album)').strip()
        date=str(t.get('date') or '').strip()
        t['kind']='item';t['artist']=artist;t['artists']=artists;t['albumartist']=aa;t['albumartists']=albumartists;t['album']=album
        t['duration']=_duration_hms(t.get('duration_ms'))
        t['art']=_local_art_url(t.get('cover_path'))
        track_artist_ids=[]
        for artist_name in artists:
            aid='local-artist:'+hashlib.sha1(artist_name.casefold().encode('utf-8','ignore')).hexdigest()[:20]
            artist_names[aid]=artist_name
            if aid not in track_artist_ids: track_artist_ids.append(aid)
        for aa_name in albumartists: albumartist_names[aa_name.casefold()]=aa_name
        aa_seed='\x1f'.join(sorted({x.casefold() for x in albumartists}))
        seed='\0'.join((aa_seed,album.casefold(),date))
        alid='local-album:'+hashlib.sha1(seed.encode('utf-8','ignore')).hexdigest()[:24]
        rec=albums.setdefault(alid,{'id':alid,'title':album,'artist':aa,'albumartist':aa,'albumartists':list(albumartists),'date':date,'tracks':[],'art':t.get('art','')})
        for aa_name in albumartists:
            if aa_name.casefold() not in {x.casefold() for x in rec.get('albumartists',[])}: rec.setdefault('albumartists',[]).append(aa_name)
        rec['tracks'].append(t)
        if not rec.get('art') and t.get('art'):rec['art']=t['art']
        t['_track_artist_ids']=track_artist_ids
    # album details + rows
    rows=[]
    albums_by_artist={k:[] for k in artist_names}
    albums_by_aa={k:[] for k in albumartist_names}
    for alid,d in albums.items():
        d['tracks'].sort(key=lambda t:(_num(t.get('disc'),0),_num(t.get('track'),9999),str(t.get('file_name','')).casefold()))
        dk=_date_key(d.get('date','')); d['date_key']=dk;d['year']=dk[0]
        d['genres']=_genres_from_tracks(d['tracks'])
        STATE['nav_cache'][('album_details',alid)]=d
        row={'id':alid,'title':d['title'],'art':d.get('art',''),'year':d['year'],'date':d.get('date',''),'date_key':dk,'artist':d['artist'],'albumartists':list(d.get('albumartists') or [d['artist']]),'genres':d['genres']}
        rows.append(row)
        track_artist_ids=[]
        for t in d['tracks']:
            for x in (t.get('_track_artist_ids') or []):
                if x and x not in track_artist_ids:track_artist_ids.append(x)
        for x in track_artist_ids:albums_by_artist.setdefault(x,[]).append(dict(row))
        for aa_name in (d.get('albumartists') or [d.get('albumartist') or d.get('artist')]):
            if aa_name: albums_by_aa.setdefault(aa_name.casefold(),[]).append(dict(row))
    trackartists=[{'id':aid,'title':name,'art':next((r.get('art','') for r in albums_by_artist.get(aid,[]) if r.get('art')),'')} for aid,name in artist_names.items()]
    trackartists.sort(key=lambda x:x['title'].casefold())
    albumartists=[{'id':'albumartist:'+name,'title':name,'art':next((r.get('art','') for r in albums_by_aa.get(k,[]) if r.get('art')),'')} for k,name in albumartist_names.items()]
    albumartists.sort(key=lambda x:x['title'].casefold())
    for aid,rr in albums_by_artist.items():STATE['nav_cache'][('albums',aid)]=rr
    for k,rr in albums_by_aa.items():STATE['nav_cache'][('albums_albumartist',k)]=rr
    for r in rows:
        r['artist_id']='albumartist:'+r.get('artist','');r['artist_name']=r.get('artist','')
    alpha=sorted(rows,key=lambda x:(x.get('title','').casefold(),x.get('artist_name','').casefold()))
    chrono=sorted(rows,key=lambda x:(x.get('date_key',(9999,12,31)),x.get('title','').casefold()))
    STATE['nav_cache'][('artists','trackartist')]=trackartists
    STATE['nav_cache'][('artists','albumartist')]=albumartists
    STATE['nav_cache'][('all_albums','alpha')]=alpha
    STATE['nav_cache'][('all_albums','chrono')]=chrono
    STATE['nav_cache'][('all_albums','genres')]=alpha
    STATE['library_stats_cache']=None
    print(f"[Local] catalogue : {len(trackartists)} artiste(s), {len(albumartists)} AlbumArtist, {len(albums)} album(s), {len(tracks)} piste(s)")

def activate_local_catalog(catalog,uri,name):
    with STATE['library_lock']:
        STATE['nav_cache'].clear();STATE['artists_root_id']=None
        STATE['source_type']='local';STATE['local_tree_uri']=uri;STATE['local_tree_name']=name;STATE['local_catalog_ready']=False
        STATE['active_source_key']='local:'+uri;STATE['active_source_name']=name or 'Bibliothèque locale'
        STATE['source_generation']=int(STATE.get('source_generation',0))+1
        active_source_cache_dir().mkdir(parents=True,exist_ok=True)
        _build_local_nav(catalog)
        STATE['local_scan_done']=len(catalog.get('tracks') or []);STATE['local_catalog_ready']=True
        try:active_local_catalog_file().write_text(json.dumps(catalog,ensure_ascii=False),encoding='utf-8')
        except Exception as e:print('[Local] catalogue non persisté:',repr(e))
        save_library_index()

def _local_progress_publisher(uri,name,stop_event):
    """Publie quelques snapshots SAF dans la navigation sans freiner le scan."""
    bridge=_android_local_bridge()
    if bridge is None:return
    try:path=Path(str(bridge.getCatalogPath(uri) or ''))
    except Exception:return
    last_stamp=0;last_count=-1;last_publish=0.0
    while not stop_event.wait(1.0):
        try:
            st=path.stat();stamp=st.st_mtime_ns
            if stamp==last_stamp:continue
            last_stamp=stamp
            catalog=json.loads(path.read_text(encoding='utf-8'))
            tracks=catalog.get('tracks') or [];count=len(tracks)
            if not count:continue
            now=time.monotonic()
            # APK_0.880 : un refresh peut ne changer que des tags, donc le nombre de
            # pistes reste identique. Le mtime du snapshot reste alors notre signal.
            # On conserve la limitation à ~5 s pour ne pas reconstruire la navigation
            # en boucle pendant un gros scan.
            if last_count>=0 and abs(count-last_count)<512 and now-last_publish<5.0:continue
            if STATE.get('source_type')=='local' and STATE.get('local_tree_uri')==uri:
                activate_local_catalog(catalog,uri,name)
                STATE['local_scan_done']=count
                last_count=count;last_publish=now
        except (OSError,ValueError,TypeError):
            continue
        except Exception as e:
            print('[Local] publication progressive ignorée:',repr(e))


def _scan_local_worker(uri,name):
    STATE['local_scan_running']=True;STATE['local_scan_error']=''
    stop_progress=threading.Event();progress_thread=None
    try:
        bridge=_android_local_bridge()
        if bridge is None:raise RuntimeError('Scanner local disponible uniquement dans l’APK Android')
        progress_thread=threading.Thread(target=_local_progress_publisher,args=(uri,name,stop_progress),name='mp3f-local-progress',daemon=True)
        progress_thread.start()
        path=str(bridge.scanTreeToFile(uri))
        catalog=json.loads(Path(path).read_text(encoding='utf-8'))
        if STATE.get('source_type')!='local' or STATE.get('local_tree_uri')!=uri:
            target=Path.home()/'.fredplayer'/'cache'/'sources'/_safe_source_key('local:'+uri)/'local_catalog.json'
            target.parent.mkdir(parents=True,exist_ok=True)
            target.write_text(json.dumps(catalog,ensure_ascii=False),encoding='utf-8')
            print('[Local] catalogue non actif sauvegardé sans remplacer la vue')
            return
        activate_local_catalog(catalog,uri,name)
        STATE['local_scan_done']=len(catalog.get('tracks') or [])
    except Exception as e:
        STATE['local_scan_error']=repr(e);print('[Local] scan impossible:',repr(e))
    finally:
        stop_progress.set()
        STATE['local_scan_running']=False
        # APK_0.880 : si l'utilisateur demande un refresh pendant qu'un scan est
        # déjà en cours, ne pas perdre la demande. Un seul second passage est coalescé.
        if STATE.pop('local_rescan_pending',False) and STATE.get('source_type')=='local' and STATE.get('local_tree_uri')==uri:
            threading.Thread(target=_scan_local_worker,args=(uri,name),name='mp3f-local-rescan-pending',daemon=True).start()

def set_local_library(uri,name='Bibliothèque locale'):
    uri=str(uri or '').strip();name=str(name or 'Bibliothèque locale').strip() or 'Bibliothèque locale'
    if not uri:return False
    STATE['source_type']='local';STATE['local_tree_uri']=uri
    save_upnp_prefs()
    save_local_prefs(uri,name,True)
    sp=load_smb_prefs()
    if sp.get('server'): save_smb_prefs(sp.get('server',''),sp.get('share',''),sp.get('folder',''),sp.get('name','Bibliothèque SMB'),False)
    STATE['local_tree_uri']=uri;STATE['local_tree_name']=name
    # Cache déjà disponible : affichage immédiat, puis rescan incrémental en arrière-plan.
    STATE['active_source_key']='local:'+uri;STATE['active_source_name']=name;STATE['source_type']='local';STATE['local_catalog_ready']=False
    _source_choice_save()
    try:
        if active_local_catalog_file().exists():
            catalog=json.loads(active_local_catalog_file().read_text(encoding='utf-8'))
            if catalog.get('tracks'):
                activate_local_catalog(catalog,uri,name)
                if not STATE.get('local_scan_running'):
                    threading.Thread(target=_scan_local_worker,args=(uri,name),name='mp3f-local-rescan',daemon=True).start()
                return True
            print('[Local] catalogue vide ignoré : nouvelle indexation SAF')
    except Exception:pass
    STATE['nav_cache'].clear();STATE['local_catalog_ready']=False
    threading.Thread(target=_scan_local_worker,args=(uri,name),name='mp3f-local-scan',daemon=True).start()
    return True

def restore_local_library_selection():
    p=load_local_prefs()
    if not p.get('active') or not p.get('uri'):return False
    uri=str(p.get('uri'));name=str(p.get('name') or 'Bibliothèque locale')
    STATE['active_source_key']='local:'+uri;STATE['active_source_name']=name;STATE['source_type']='local';STATE['local_tree_uri']=uri;STATE['local_tree_name']=name
    try:
        if active_local_catalog_file().exists():
            catalog=json.loads(active_local_catalog_file().read_text(encoding='utf-8'))
            if catalog.get('tracks'):
                activate_local_catalog(catalog,uri,name)
                if not STATE.get('local_scan_running'):
                    threading.Thread(target=_scan_local_worker,args=(uri,name),name='mp3f-local-restore-rescan',daemon=True).start()
                return True
            print('[Local] restauration : catalogue vide, relance du scan SAF')
    except Exception as e:print('[Local] restauration cache impossible:',repr(e))
    STATE['nav_cache'].clear();threading.Thread(target=_scan_local_worker,args=(uri,name),name='mp3f-local-scan',daemon=True).start()
    return True

def reactivate_last_local_library():
    """APK_046 — réactive le dernier dossier local mémorisé sans rouvrir le
    sélecteur Android."""
    p=load_local_prefs()
    if not p.get('uri'):
        return False
    sp=load_smb_prefs()
    if sp.get('server'):
        save_smb_prefs(sp.get('server',''),sp.get('share',''),sp.get('folder',''),sp.get('name','Bibliothèque SMB'),False)
    save_local_prefs(p.get('uri'),p.get('name','Bibliothèque locale'),True)
    return restore_local_library_selection()

def _source_choice_read():
    """Independent of renderer preferences. Also migrates old 0.63 entries."""
    try:
        data=json.loads(SOURCE_PREFS_FILE.read_text(encoding='utf-8'))
        if isinstance(data,dict) and data.get('type') in ('local','smb','upnp'):
            return data
    except (OSError,ValueError,TypeError): pass
    old=load_upnp_prefs().get('last_source') or {}
    return old if isinstance(old,dict) else {}

def _source_choice_save():
    """Only called for an explicit musical source selection, never for a renderer."""
    typ=STATE.get('source_type')
    choice={'type':typ,'key':STATE.get('active_source_key',''),'name':STATE.get('active_source_name','')}
    if typ=='local':choice['uri']=STATE.get('local_tree_uri','')
    elif typ=='smb':
        choice.update(server=STATE.get('smb_server',''),share=STATE.get('smb_share',''),folder=STATE.get('smb_folder',''))
    elif typ=='upnp':choice['server']=STATE.get('upnp_selected_server')
    else:return
    SOURCE_PREFS_FILE.parent.mkdir(parents=True,exist_ok=True)
    temp=SOURCE_PREFS_FILE.with_suffix('.tmp')
    temp.write_text(json.dumps(choice,ensure_ascii=False,indent=2),encoding='utf-8')
    temp.replace(SOURCE_PREFS_FILE)

def restore_persisted_library_selection():
    """Restaure la source locale/SMB active de la session précédente.

    L'ancien code possédait les fonctions de restauration mais ne les appelait
    jamais au démarrage de l'APK. SMB est prioritaire uniquement si sa préférence
    est explicitement marquée active ; sinon on restaure la bibliothèque locale.
    """
    saved=_source_choice_read()
    typ=saved.get('type')
    if typ=='upnp':
        srv=saved.get('server')
        if isinstance(srv,dict) and (srv.get('location') or srv.get('udn')):
            STATE['upnp_selected_server']=srv
            try:
                # Refresh the endpoint if reachable, but retain the source and
                # its cached catalog even when Wi-Fi/Emby is temporarily offline.
                fresh=[]
                if srv.get('location'):fresh=_describe_upnp_location(srv['location'])
                match=next((d for d in fresh if d.get('kind')=='server' and _upnp_device_id(d)==_upnp_device_id(srv)),None)
                if match:
                    STATE['upnp_selected_server']=match
                    activate_library_source(match)
                    return True
            except Exception as e:print('[Bibliothèque] UPnP temporairement indisponible:',repr(e))
            with STATE['library_lock']:
                STATE['source_type']='upnp'
                STATE['active_source_key']=saved.get('key') or srv.get('udn') or srv.get('location')
                STATE['active_source_name']=saved.get('name') or srv.get('name') or 'MediaServer'
                STATE['source_ip']=srv.get('ip') or STATE.get('source_ip')
                STATE['nav_cache'].clear()
                load_library_index()
            return True
        return False
    if typ=='local':
        lp=load_local_prefs()
        uri=saved.get('uri') or lp.get('uri')
        if uri: return set_local_library(uri,next((x.get('name') for x in lp.get('libraries',[]) if x.get('uri')==uri),lp.get('name','Bibliothèque locale')))
    if typ=='smb':return reactivate_last_smb_library()
    sp=load_smb_prefs()
    if sp.get('active') and sp.get('server') and sp.get('share'):return restore_smb_library_selection()
    lp=load_local_prefs()
    if lp.get('active') and lp.get('uri'):return restore_local_library_selection()
    return False

def local_snapshot():
    st={'libraries':local_libraries(),'scanning':bool(STATE.get('local_scan_running')),'error':STATE.get('local_scan_error',''),'tracks':STATE.get('local_scan_done',0),'uri':STATE.get('local_tree_uri',''),'name':STATE.get('local_tree_name',''),'active':STATE.get('source_type')=='local','ready':bool(STATE.get('local_catalog_ready'))}
    bridge=_android_local_bridge()
    if bridge is not None:
        try:st.update(json.loads(str(bridge.getScanStatusJson())))
        except Exception:pass
    return st

def _content_service_from_device(d):
    for svc in (d or {}).get('services',[]) or []:
        if 'ContentDirectory' in str(svc.get('service_type','')):
            return svc
    return None

def _avtransport_service_from_device(d):
    for svc in (d or {}).get('services',[]) or []:
        if 'AVTransport' in str(svc.get('service_type','')):
            return svc
    return None

def _selected_renderer_full():
    sel=STATE.get('upnp_selected_renderer') or {}
    ident=_upnp_device_id(sel) if sel else ''
    for d in STATE.get('upnp_renderers',[]):
        if ident and _upnp_device_id(d)==ident:
            return d
    return None

def _renderer_endpoint():
    url=STATE.get('active_avtransport_control_url') or ''
    st=STATE.get('active_avtransport_service_type') or 'urn:schemas-upnp-org:service:AVTransport:1'
    if url:
        return url,st
    # Ne jamais router une lecture vers une adresse historique implicite.
    # Une source (locale ou DLNA) n'est PAS une destination audio.
    # Un renderer distant doit avoir été explicitement choisi et résolu.
    raise RuntimeError('Aucun Renderer UPnP sélectionné : choisissez « Lecteur Android » ou un Renderer disponible dans Destinations audio')

def _selected_server_full():
    sel=STATE.get('upnp_selected_server') or {}
    ident=_upnp_device_id(sel) if sel else ''
    for d in STATE.get('upnp_servers',[]):
        if ident and _upnp_device_id(d)==ident:return d
    return None

def _library_source_endpoint():
    url=STATE.get('active_content_control_url') or ''
    st=STATE.get('active_content_service_type') or ''
    if url and st:return url,st
    raise RuntimeError('Aucune bibliothèque UPnP sélectionnée')

def _is_ca1000t_server(server):
    """Reconnaît le MediaServer du CA1000T sans se baser sur l'IP courante.

    Important : l'IP de la source change précisément quand on sélectionne un autre
    MediaServer. L'utiliser ici ferait passer n'importe quel serveur pour le CA1000T.
    """
    if not server:
        return False
    text=' '.join(str(server.get(k) or '') for k in ('name','model','manufacturer','udn','location')).casefold()
    return ('ca1000t' in text or 'ca 1000t' in text or SERVER_UUID.casefold() in text)

def activate_library_source(server=None, load_cache=True):
    """Bascule atomiquement la bibliothèque de navigation vers un MediaServer.

    Beta-AddUPnP3a : chaque changement de source vide l'état de navigation courant,
    recharge uniquement le cache de la nouvelle source et conserve au CA1000T sa clé
    historique ca1000t:<ip>. Le verrou empêche une requête de l'ancienne source de
    finir après la bascule et de polluer le nouveau cache.
    """
    with STATE['library_lock']:
        try:
            if STATE.get('nav_cache'):
                save_library_index()
        except Exception as e:
            print('[Bibliothèque] sauvegarde avant bascule impossible:',repr(e))

        STATE['source_type']='upnp'
        lp=load_local_prefs()
        if lp.get('uri'): save_local_prefs(lp.get('uri'),lp.get('name','Bibliothèque locale'),False)
        if server:
            svc=_content_service_from_device(server)
            if not svc:
                raise RuntimeError('ContentDirectory introuvable sur ce MediaServer')
            source_ip=server.get('ip') or STATE.get('source_ip') or STATE.get('ca_ip') or CA_IP_DEFAULT
            STATE['source_ip']=source_ip
            # ca_ip reste un alias historique de la SOURCE uniquement. Il ne doit plus
            # jamais être modifié lors d'un changement de renderer.
            STATE['ca_ip']=source_ip
            if _is_ca1000t_server(server):
                # Conserve la clé historique du CA1000T pour réutiliser les anciens caches.
                STATE['active_source_key']='ca1000t:'+str(source_ip)
            else:
                STATE['active_source_key']=server.get('udn') or server.get('location') or ('server:'+source_ip)
            STATE['active_source_name']=server.get('name') or source_ip or 'MediaServer'
            STATE['active_content_control_url']=svc.get('control_url','')
            STATE['active_content_service_type']=svc.get('service_type','') or CONTENT_TYPE
        else:
            source_ip=STATE.get('source_ip') or STATE.get('ca_ip') or CA_IP_DEFAULT
            STATE['source_ip']=source_ip; STATE['ca_ip']=source_ip
            STATE['active_source_key']=''
            STATE['active_source_name']='Aucune bibliothèque sélectionnée'
            STATE['active_content_control_url']=''
            STATE['active_content_service_type']=''

        STATE['source_generation']=int(STATE.get('source_generation',0))+1
        STATE['artists_root_id']=None
        STATE['nav_cache']={}
        STATE['library_update_id']=None
        STATE['recent_album_watch']={}
        active_source_cache_dir().mkdir(parents=True,exist_ok=True)
        loaded=load_library_index() if load_cache else False
        print(f"[Bibliothèque] source active : {STATE['active_source_name']} — cache {'chargé' if loaded else 'à construire'}")
    return True

def _artist_thumb_name(artist_id,mode):
    raw=f"{artist_id}|{mode}".encode("utf-8","ignore")
    return hashlib.sha1(raw).hexdigest()+".img"

def artist_thumb_path(artist_id,mode):
    return active_artist_thumb_dir()/_artist_thumb_name(artist_id,mode)

def download_artist_thumb(artist_id,mode):
    path=artist_thumb_path(artist_id,mode)
    if path.exists() and path.stat().st_size>0:
        return path
    art=artist_cover(artist_id,mode)
    if not art:return None
    active_artist_thumb_dir().mkdir(parents=True,exist_ok=True)
    if str(art).startswith('/local-art/'):
        key=str(art).rsplit('/',1)[-1];src=STATE.get('local_art_files',{}).get(key,'')
        try:
            data=Path(src).read_bytes();path.write_bytes(data)
            ctype='image/png' if data.startswith(b'\x89PNG') else ('image/webp' if data.startswith(b'RIFF') and b'WEBP' in data[:16] else 'image/jpeg')
            path.with_suffix(path.suffix+'.type').write_text(ctype,encoding='ascii',errors='ignore')
            return path
        except Exception:return None
    tmp=path.with_suffix('.part')
    try:
        req=urllib.request.Request(art,headers={"User-Agent":f"FredPlayer-Integrated-Lab/{VERSION}"})
        with urllib.request.urlopen(req,timeout=12) as r:
            data=r.read(); ctype=r.headers.get_content_type() or 'image/jpeg'
        if not data:return None
        tmp.write_bytes(data); tmp.replace(path)
        # persist MIME alongside image; trivial but avoids guessing on reload
        path.with_suffix(path.suffix+'.type').write_text(ctype,encoding='ascii',errors='ignore')
        print(f"[Pochettes] cache local {artist_id}: {len(data)/1024:.0f} KiB")
        return path
    except Exception as e:
        try:
            if tmp.exists():tmp.unlink()
        except:pass
        print(f"[Pochettes] cache local impossible {artist_id}: {e!r}")
        return None

def artist_thumb_type(path):
    try:return path.with_suffix(path.suffix+'.type').read_text(encoding='ascii').strip() or 'image/jpeg'
    except:return 'image/jpeg'

def _gapless_album_key(album_id):
    raw=f"{STATE.get('ca_ip','')}|{album_id}".encode("utf-8","ignore")
    return hashlib.sha1(raw).hexdigest()

def gapless_cache_dir(album_id):
    return GAPLESS_CACHE_ROOT/_gapless_album_key(album_id)

def gapless_manifest_path(album_id):
    return gapless_cache_dir(album_id)/"manifest.json"

def gapless_manifest_for_items(album_id,items):
    return {
        "version":1,
        "album_id":str(album_id),
        "ca_ip":STATE.get("ca_ip",""),
        "tracks":[
            {
                "url":it.get("url",""),
                "size":str(it.get("size","") or ""),
                "duration":str(it.get("duration","") or ""),
                "title":it.get("title",""),
            }
            for it in items
        ],
    }

def prepare_gapless_cache(album_id,items):
    """Ouvre le cache persistant de l'album.
    S'il ne correspond plus aux ressources annoncées par le CA1000T,
    le cache de cet album est invalidé proprement.
    """
    root=gapless_cache_dir(album_id)
    manifest=gapless_manifest_for_items(album_id,items)
    mp=gapless_manifest_path(album_id)

    valid=False
    try:
        if mp.exists():
            old=json.loads(mp.read_text(encoding="utf-8"))
            valid=(old==manifest)
    except Exception:
        valid=False

    if root.exists() and not valid:
        shutil.rmtree(root,ignore_errors=True)
        print("[Cache gapless] album modifié — cache invalidé")

    root.mkdir(parents=True,exist_ok=True)
    try:
        mp.write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding="utf-8")
    except Exception as e:
        print("[Cache gapless] manifeste non écrit:",repr(e))

    hits=0
    for i,it in enumerate(items):
        p=root/f"{i:03d}.flac"
        expected=_num(it.get("size"),0)
        if p.exists() and p.stat().st_size>0:
            # Si le serveur fournit une taille, elle doit correspondre exactement.
            if expected and p.stat().st_size!=expected:
                try:p.unlink()
                except:pass
            else:
                hits+=1

    if hits:
        print(f"[Cache gapless] {hits}/{len(items)} piste(s) déjà disponible(s)")
    else:
        print("[Cache gapless] album absent du cache — premier passage")

    return root


def _xml_text(node,name,default=''):
    for el in node.iter():
        if el.tag.rsplit('}',1)[-1]==name:
            return (el.text or '').strip()
    return default

def _device_services(device,base_url):
    services=[]
    for el in device.iter():
        if el.tag.rsplit('}',1)[-1]!='service':continue
        st=_xml_text(el,'serviceType')
        cid=_xml_text(el,'controlURL')
        eid=_xml_text(el,'eventSubURL')
        sid=_xml_text(el,'SCPDURL')
        if st:
            services.append({'service_type':st,
                             'control_url':urllib.parse.urljoin(base_url,cid),
                             'event_url':urllib.parse.urljoin(base_url,eid),
                             'scpd_url':urllib.parse.urljoin(base_url,sid)})
    return services

def _describe_upnp_location(location,advertised_st=''):
    """Charge la description UPnP et retourne les MediaServer/MediaRenderer décrits."""
    try:
        req=urllib.request.Request(location,headers={'User-Agent':f'FredPlayer/{VERSION}'})
        with urllib.request.urlopen(req,timeout=2.0) as r: raw=r.read()
        root=ET.fromstring(raw)
    except Exception as e:
        print('[UPnP] description inaccessible',location,repr(e));return []
    urlbase=_xml_text(root,'URLBase') or location
    found=[]
    for dev in root.iter():
        if dev.tag.rsplit('}',1)[-1]!='device':continue
        dtype=_xml_text(dev,'deviceType')
        if 'MediaServer' not in dtype and 'MediaRenderer' not in dtype:continue
        try:host=urllib.parse.urlparse(location).hostname or ''
        except:host=''
        kind='server' if 'MediaServer' in dtype else 'renderer'
        found.append({
            'kind':kind,
            'name':_xml_text(dev,'friendlyName') or host or kind,
            'manufacturer':_xml_text(dev,'manufacturer'),
            'model':_xml_text(dev,'modelName'),
            'udn':_xml_text(dev,'UDN'),
            'device_type':dtype,
            'location':location,
            'ip':host,
            'st':advertised_st,
            'services':_device_services(dev,urlbase),
        })
    return found

def discover_upnp_devices(timeout=1.8):
    """Découvre les MediaServer et MediaRenderer du LAN via SSDP M-SEARCH."""
    targets=('urn:schemas-upnp-org:device:MediaServer:1',
             'urn:schemas-upnp-org:device:MediaRenderer:1')
    locations={}
    sock=socket.socket(socket.AF_INET,socket.SOCK_DGRAM,socket.IPPROTO_UDP)
    sock.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)
    local_ip=''
    try:
        local_ip=local_ip_for(STATE.get('renderer_ip') or STATE.get('source_ip') or STATE.get('ca_ip') or CA_IP_DEFAULT)
        if local_ip and local_ip!='127.0.0.1':
            sock.bind((local_ip,0))
            try:sock.setsockopt(socket.IPPROTO_IP,socket.IP_MULTICAST_IF,socket.inet_aton(local_ip))
            except OSError:pass
    except Exception as e:
        print('[UPnP] bind interface auto impossible:',repr(e))
    sock.settimeout(.25)
    try:
        for st in targets:
            msg=("M-SEARCH * HTTP/1.1\r\n"
                 "HOST: 239.255.255.250:1900\r\n"
                 "MAN: \"ssdp:discover\"\r\n"
                 "MX: 1\r\n"
                 f"ST: {st}\r\n\r\n").encode('ascii')
            sock.sendto(msg,('239.255.255.250',1900))
        deadline=time.time()+timeout
        while time.time()<deadline:
            try:data,addr=sock.recvfrom(65535)
            except socket.timeout:continue
            text=data.decode('utf-8','replace')
            headers={}
            for line in text.splitlines()[1:]:
                if ':' in line:
                    k,v=line.split(':',1);headers[k.strip().lower()]=v.strip()
            loc=headers.get('location','')
            if loc:locations[loc]=headers.get('st','')
    finally:
        sock.close()
    devices=[]
    seen=set()
    for loc,st in locations.items():
        for d in _describe_upnp_location(loc,st):
            key=(d.get('udn') or d.get('location'),d.get('kind'))
            if key in seen:continue
            seen.add(key);devices.append(d)
    servers=sorted((d for d in devices if d['kind']=='server'),key=lambda x:x['name'].casefold())
    renderers=sorted((d for d in devices if d['kind']=='renderer'),key=lambda x:x['name'].casefold())
    return servers,renderers

def scan_upnp_devices():
    lock=STATE['upnp_scan_lock']
    if not lock.acquire(blocking=False):return False
    STATE['upnp_scan_running']=True;STATE['upnp_scan_error']=''
    try:
        servers,renderers=discover_upnp_devices()
        STATE['upnp_servers']=servers;STATE['upnp_renderers']=renderers;STATE['upnp_last_scan']=time.time()
        sel=STATE.get('upnp_selected_server') or {}
        sid=_upnp_device_id(sel) if sel else ''
        match=next((d for d in servers if sid and _upnp_device_id(d)==sid),None)
        if match:
            svc=_content_service_from_device(match)
            if svc:
                slim={k:match.get(k,'') for k in ('kind','name','manufacturer','model','udn','device_type','location','ip')}
                slim['content_control_url']=svc.get('control_url','');slim['content_service_type']=svc.get('service_type','')
                STATE['upnp_selected_server']=slim
                target_key=('ca1000t:'+str(match.get('ip') or '')) if _is_ca1000t_server(match) else (match.get('udn') or match.get('location') or ('server:'+str(match.get('ip') or '')))
                if STATE.get('source_type') in ('local','smb'):
                    # Une découverte SSDP ne doit jamais chasser une bibliothèque fichier active.
                    pass
                elif target_key!=STATE.get('active_source_key'):
                    # Source is restored independently; discovery may refresh its
                    # endpoint, not substitute a different music library.
                    if _upnp_device_id(match)==_upnp_device_id(STATE.get('upnp_selected_server')):
                        activate_library_source(match)
                else:
                    # Même source : rafraîchit seulement son endpoint, sans vider/recharger nav_cache.
                    STATE['source_ip']=match.get('ip') or STATE.get('source_ip'); STATE['ca_ip']=STATE.get('source_ip')
                    STATE['active_content_control_url']=svc.get('control_url','')
                    STATE['active_content_service_type']=svc.get('service_type','') or CONTENT_TYPE
                save_upnp_prefs()
        # Réhydrate aussi le renderer sélectionné et son vrai endpoint AVTransport.
        rsel=STATE.get('upnp_selected_renderer') or {}
        rid=_upnp_device_id(rsel) if rsel else ''
        rmatch=next((d for d in renderers if rid and _upnp_device_id(d)==rid),None)
        if rmatch:
            rsvc=_avtransport_service_from_device(rmatch)
            rslim={k:rmatch.get(k,'') for k in ('kind','name','manufacturer','model','udn','device_type','location','ip')}
            if rsvc:
                rslim['avtransport_control_url']=rsvc.get('control_url','')
                rslim['avtransport_service_type']=rsvc.get('service_type','')
                STATE['active_avtransport_control_url']=rsvc.get('control_url','')
                STATE['active_avtransport_service_type']=rsvc.get('service_type','') or 'urn:schemas-upnp-org:service:AVTransport:1'
            STATE['upnp_selected_renderer']=rslim
            STATE['renderer_ip']=rmatch.get('ip') or STATE.get('renderer_ip')
            STATE['renderer_name']=rmatch.get('name') or STATE.get('renderer_name','MediaRenderer')
            save_upnp_prefs()
        print(f"[UPnP] découverte : {len(servers)} serveur(s), {len(renderers)} renderer(s)")
        for d in servers:print(f"[UPnP] MediaServer : {d['name']} ({d['ip']})")
        for d in renderers:print(f"[UPnP] MediaRenderer : {d['name']} ({d['ip']})")
        return True
    except Exception as e:
        STATE['upnp_scan_error']=repr(e);print('[UPnP] scan impossible:',repr(e));return False
    finally:
        STATE['upnp_scan_running']=False;lock.release()

def load_upnp_prefs():
    try:
        d=json.loads(UPNP_PREFS_FILE.read_text(encoding='utf-8'))
        if not isinstance(d,dict):return {}
        return d
    except:return {}

def save_upnp_prefs():
    UPNP_PREFS_FILE.parent.mkdir(parents=True,exist_ok=True)
    data={
        'server':STATE.get('upnp_selected_server'),
        'renderer':STATE.get('upnp_selected_renderer'),
        'audio_output':STATE.get('audio_output','android'),
        'audio_engine':STATE.get('audio_engine','android'),
        'last_source': load_upnp_prefs().get('last_source') or _source_choice_read(),
    }
    tmp=UPNP_PREFS_FILE.with_suffix('.tmp')
    tmp.write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8')
    tmp.replace(UPNP_PREFS_FILE)

def _upnp_device_id(d):
    return (d or {}).get('udn') or (d or {}).get('location') or ''

def _upnp_select(kind, ident):
    devices=STATE.get('upnp_servers' if kind=='server' else 'upnp_renderers',[])
    chosen=next((d for d in devices if _upnp_device_id(d)==ident),None)
    if not chosen:return None
    slim={k:chosen.get(k,'') for k in ('kind','name','manufacturer','model','udn','device_type','location','ip')}
    if kind=='server':
        sp=load_smb_prefs()
        if sp.get('server'): save_smb_prefs(sp.get('server',''),sp.get('share',''),sp.get('folder',''),sp.get('name','Bibliothèque SMB'),False)
        svc=_content_service_from_device(chosen)
        if svc:
            slim['content_control_url']=svc.get('control_url','');slim['content_service_type']=svc.get('service_type','')
        STATE['upnp_selected_server']=slim
        activate_library_source(chosen)
        _source_choice_save()
    else:
        svc=_avtransport_service_from_device(chosen)
        if not svc:
            raise RuntimeError('AVTransport introuvable sur ce MediaRenderer')
        slim['avtransport_control_url']=svc.get('control_url','')
        slim['avtransport_service_type']=svc.get('service_type','')
        STATE['upnp_selected_renderer']=slim
        # Renderer et Source sont maintenant totalement indépendants.
        STATE['renderer_ip']=slim.get('ip') or STATE.get('renderer_ip') or ''
        STATE['renderer_name']=slim.get('name') or STATE.get('renderer_name','MediaRenderer')
        STATE['active_avtransport_control_url']=svc.get('control_url','')
        STATE['active_avtransport_service_type']=svc.get('service_type','') or 'urn:schemas-upnp-org:service:AVTransport:1'
        # Choisir un renderer doit réellement quitter la sortie Android.
        choose_audio_output('renderer')
        STATE['expected_renderer_uri']=''; STATE['external_takeover']=False
    save_upnp_prefs()
    print(f"[UPnP] sélection {kind} : {slim.get('name')} ({slim.get('ip')})")
    return slim

def restore_upnp_selection():
    p=load_upnp_prefs()
    if p.get('audio_output') in ('android','renderer'):
        STATE['audio_output']=p['audio_output']
    if p.get('audio_engine') in ('android','virtuoso'):
        STATE['audio_engine']=p['audio_engine']
    if isinstance(p.get('server'),dict):STATE['upnp_selected_server']=p['server']
    if isinstance(p.get('renderer'),dict):
        STATE['upnp_selected_renderer']=p['renderer']
        if p['renderer'].get('name'):STATE['renderer_name']=p['renderer']['name']
        if p['renderer'].get('ip'):STATE['renderer_ip']=p['renderer']['ip']
        if p['renderer'].get('avtransport_control_url'):STATE['active_avtransport_control_url']=p['renderer']['avtransport_control_url']
        if p['renderer'].get('avtransport_service_type'):STATE['active_avtransport_service_type']=p['renderer']['avtransport_service_type']

def upnp_snapshot():
    def slim(d):
        return {k:d.get(k,'') for k in ('kind','name','manufacturer','model','udn','device_type','location','ip')}
    return {'servers':[slim(d) for d in STATE.get('upnp_servers',[])],
            'renderers':[slim(d) for d in STATE.get('upnp_renderers',[])],
            'selected_server':STATE.get('upnp_selected_server'),
            'selected_renderer':STATE.get('upnp_selected_renderer'),
            'scanning':bool(STATE.get('upnp_scan_running')),
            'last_scan':STATE.get('upnp_last_scan',0),
            'error':STATE.get('upnp_scan_error',''),'active_source_name':STATE.get('active_source_name','Aucune bibliothèque sélectionnée'),'active_source_key':STATE.get('active_source_key',''),'source_generation':STATE.get('source_generation',0),'source_type':STATE.get('source_type','upnp'),'audio_output':STATE.get('audio_output','android'),'audio_engine':STATE.get('audio_engine','android'),'local':local_snapshot(),'smb':smb_snapshot()}

def discover_renderer_name(ip):
    """Best-effort UPnP friendlyName discovery for the configured renderer.
    Failure is harmless: the UI falls back to CA1000T / the configured IP.
    """
    msg=("M-SEARCH * HTTP/1.1\r\n"
         "HOST: 239.255.255.250:1900\r\n"
         "MAN: \"ssdp:discover\"\r\n"
         "MX: 1\r\n"
         "ST: urn:schemas-upnp-org:device:MediaRenderer:1\r\n\r\n").encode('ascii')
    sock=socket.socket(socket.AF_INET,socket.SOCK_DGRAM,socket.IPPROTO_UDP)
    sock.settimeout(.9)
    try:
        sock.sendto(msg,("239.255.255.250",1900))
        deadline=time.time()+1.0
        while time.time()<deadline:
            try:data,_=sock.recvfrom(65535)
            except socket.timeout:break
            text=data.decode('utf-8','replace')
            m=re.search(r'(?im)^LOCATION:\s*(\S+)',text)
            if not m:continue
            loc=m.group(1).strip()
            try:host=urllib.parse.urlparse(loc).hostname
            except:host=None
            if host!=ip:continue
            try:
                with urllib.request.urlopen(loc,timeout=1.5) as r:xml=r.read()
                root=ET.fromstring(xml)
                for el in root.iter():
                    if el.tag.rsplit('}',1)[-1]=='friendlyName' and (el.text or '').strip():
                        return el.text.strip()
            except Exception:pass
    except Exception:pass
    finally:sock.close()
    return ip or 'Périphérique non sélectionné'

def refresh_library_cache():
    """Purge uniquement les caches de navigation / illustrations.
    Ne touche ni à la lecture en cours ni au cache Gapless.
    """
    # Cache UPnP navigation en mémoire
    STATE["nav_cache"].clear()
    STATE["library_stats_cache"]=None

    # APK_042 : conserver le mapping des pochettes artistes.
    # Une vignette déjà construite reste valable et évite de reconstruire tout le mur.
    # Les nouveaux artistes recevront leur miniature à la demande.
    print("[Refresh] mapping pochettes artistes conservé")

    # Index structurel persistant : Sésame reste un vrai rafraîchissement complet.
    try:
        if active_library_index_file().exists(): active_library_index_file().unlink()
        print("[Refresh] index structurel bibliothèque purgé")
    except Exception as e:
        print("[Refresh] index structurel non purgé:",repr(e))

    # Cache Artiste de l'album :
    # on le conserve lors de Sésame pour éviter de perdre les associations ALBUMARTIST
    print("[Refresh] cache Artiste de l'album conservé")

    # Cache Année d'album lue directement dans les FLAC
    try:
        if active_albumyear_cache_file().exists():
            active_albumyear_cache_file().unlink()
        print("[Refresh] cache Année d'album purgé")
    except Exception as e:
        print("[Refresh] cache Année d'album non purgé:",repr(e))

    # Cache Genre d'album lu directement dans les FLAC
    try:
        if active_albumgenre_cache_file().exists():
            active_albumgenre_cache_file().unlink()
        print("[Refresh] cache Genre d'album purgé")
    except Exception as e:
        print("[Refresh] cache Genre d'album non purgé:",repr(e))

    # APK_042 : ne jamais purger les miniatures artistes lors d'un rafraîchissement.
    # Seules les miniatures absentes seront créées ensuite.
    try:
        active_artist_thumb_dir().mkdir(parents=True,exist_ok=True)
        print("[Refresh] miniatures artistes conservées")
    except Exception as e:
        print("[Refresh] dossier miniatures artistes indisponible:",repr(e))

    print("[Refresh] caches bibliothèque FredPlayer purgés")
    return True

def save_library_index():
    """Persiste l'index structurel léger afin que les redémarrages restent rapides."""
    try:
        artists=STATE['nav_cache'].get(('artists','trackartist'))
        all_alpha=STATE['nav_cache'].get(('all_albums','alpha'))
        if artists is None or all_alpha is None:
            return
        albums_by_artist={}
        for k,v in STATE['nav_cache'].items():
            if isinstance(k,tuple) and len(k)==2 and k[0]=='albums':
                albums_by_artist[str(k[1])]=v
        albumartists=STATE['nav_cache'].get(('artists','albumartist')) or []
        albums_by_albumartist={}
        for k,v in STATE['nav_cache'].items():
            if isinstance(k,tuple) and len(k)==2 and k[0]=='albums_albumartist':
                albums_by_albumartist[str(k[1])]=v
        payload={'system_update_id':STATE.get('library_update_id'),'artists':artists,'all_alpha':all_alpha,
                 'albums_by_artist':albums_by_artist,'albumartists':albumartists,
                 'albums_by_albumartist':albums_by_albumartist,'saved_at':time.time()}
        active_library_index_file().parent.mkdir(parents=True,exist_ok=True)
        tmp=active_library_index_file().with_suffix('.part')
        tmp.write_text(json.dumps(payload,ensure_ascii=False),encoding='utf-8')
        tmp.replace(active_library_index_file())
    except Exception as e:
        print('[Bibliothèque] index persistant non écrit:',repr(e))

def load_library_index():
    """Recharge l'index structurel sans toucher aux caches audio/Gapless."""
    try:
        d=json.loads(active_library_index_file().read_text(encoding='utf-8'))
        artists=d.get('artists') or []; all_alpha=d.get('all_alpha') or []
        def norm_row(r):
            r=dict(r)
            if isinstance(r.get('date_key'),list): r['date_key']=tuple(r['date_key'])
            return r
        all_alpha=[norm_row(r) for r in all_alpha]
        STATE['nav_cache'][('artists','trackartist')]=artists
        STATE['nav_cache'][('all_albums','alpha')]=all_alpha
        for aid,rows in (d.get('albums_by_artist') or {}).items():
            STATE['nav_cache'][('albums',aid)]=[norm_row(r) for r in rows]
        albumartists=d.get('albumartists') or []
        if albumartists:
            STATE['nav_cache'][('artists','albumartist')]=albumartists
        for name,rows in (d.get('albums_by_albumartist') or {}).items():
            STATE['nav_cache'][('albums_albumartist',name)]=[norm_row(r) for r in rows]
        STATE['library_update_id']=d.get('system_update_id')
        print(f"[Bibliothèque] index persistant chargé : {len(artists)} artiste(s), {len(albumartists)} AlbumArtist, {len(all_alpha)} entrée(s) album")
        return True
    except Exception:
        return False

def load_ui_prefs():
    defaults={"background":"#0b0c0e","accent":"#8b1e2d","nav_bg":"#0b0c0e","nav_panel":"#17191d","nav_accent":"#8b1e2d","player_bg":"#0b0c0e","player_panel":"#121417","player_accent":"#8b1e2d","adaptive":False,"dev_orientation":"auto","artist_grouping":"albumartist","artist_view_mode":"wall","album_view_mode":"wall"}
    try:
        p=json.loads(UI_PREFS_FILE.read_text(encoding="utf-8")); defaults.update(p if isinstance(p,dict) else {}); return defaults
    except:return defaults

def save_ui_prefs(p):
    try:
        UI_PREFS_FILE.parent.mkdir(parents=True,exist_ok=True)
        UI_PREFS_FILE.write_text(json.dumps(p,ensure_ascii=False,indent=2),encoding="utf-8")
    except Exception as e:print("[UI] prefs non écrites:",e)

def load_artist_cover_cache():
    try:return json.loads(ARTIST_COVER_FILE.read_text(encoding="utf-8"))
    except:return {}

def save_artist_cover_cache():
    try:
        ARTIST_COVER_FILE.parent.mkdir(parents=True,exist_ok=True)
        ARTIST_COVER_FILE.write_text(json.dumps(STATE["artist_cover_cache"],ensure_ascii=False,indent=2),encoding="utf-8")
    except Exception as e:print("[Pochettes] cache non écrit:",e)

def load_modes():
    try:return json.loads(MODE_FILE.read_text(encoding="utf-8"))
    except:return {}

def save_mode(album_id,mode):
    try:
        MODE_FILE.parent.mkdir(parents=True,exist_ok=True)
        d=load_modes(); d[album_id]=mode
        MODE_FILE.write_text(json.dumps(d,ensure_ascii=False,indent=2),encoding="utf-8")
    except Exception as e: print("[Mode] mémoire non écrite:",e)

def soap_browse(ca_ip,object_id):
    # Version légère conservée pour quelques chemins historiques de FredPlayer.
    # Elle utilise désormais, elle aussi, le ContentDirectory de la source active.
    url,service_type=_library_source_endpoint()
    body=('<?xml version="1.0"?>'
      '<s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/" '
      's:encodingStyle="http://schemas.xmlsoap.org/soap/encoding/"><s:Body>'
      f'<u:Browse xmlns:u="{service_type}"><ObjectID>{html.escape(str(object_id))}</ObjectID>'
      '<BrowseFlag>BrowseDirectChildren</BrowseFlag><Filter>*</Filter><StartingIndex>0</StartingIndex>'
      '<RequestedCount>0</RequestedCount><SortCriteria></SortCriteria></u:Browse></s:Body></s:Envelope>').encode()
    req=urllib.request.Request(url,data=body,method="POST",headers={
      "Content-Type":'text/xml; charset="utf-8"',"SOAPACTION":f'"{service_type}#Browse"',
      "User-Agent":f"FredPlayer-Integrated-Lab/{VERSION}"})
    with urllib.request.urlopen(req,timeout=10) as r: resp=r.read()
    env=ET.fromstring(resp)
    result=next((e.text or "" for e in env.iter() if e.tag.endswith("Result")),None)
    if result is None: raise RuntimeError("Browse sans Result")
    didl=ET.fromstring(result); out=[]
    for el in list(didl):
        res=el.find("{*}res")
        art=el.findtext("{*}albumArtURI") or ""
        media=(res.text or "").strip() if res is not None else ""
        out.append({"kind":el.tag.split("}")[-1],"id":el.attrib.get("id",""),
          "title":el.findtext("{*}title") or "(sans titre)","artist":el.findtext("{*}artist") or "",
          "album":el.findtext("{*}album") or "",
          "albumartist":el.findtext("{*}albumArtist") or el.findtext("{*}artist") or "",
          "art":urllib.parse.urljoin(url,art),
          "url":urllib.parse.urljoin(url,media)})
    return out


def _local(tag):
    return tag.split('}')[-1].lower()

def _extract_extra(el):
    extra={}
    for c in list(el):
        name=_local(c.tag); val=(c.text or '').strip()
        if val: extra.setdefault(name,val)
    return extra

def get_system_update_id():
    if STATE.get('source_type') in ('local','smb'):
        f=active_local_catalog_file() if STATE.get('source_type')=='local' else active_smb_catalog_file()
        return str(int(f.stat().st_mtime)) if f.exists() else '0'
    """Retourne l'identifiant de version de la bibliothèque annoncé par le ContentDirectory."""
    url,service_type=_library_source_endpoint()
    body=('<?xml version="1.0"?>'
      '<s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/" '
      's:encodingStyle="http://schemas.xmlsoap.org/soap/encoding/"><s:Body>'
      f'<u:GetSystemUpdateID xmlns:u="{service_type}"></u:GetSystemUpdateID>'
      '</s:Body></s:Envelope>').encode()
    req=urllib.request.Request(url,data=body,method='POST',headers={
      'Content-Type':'text/xml; charset="utf-8"','SOAPACTION':f'"{service_type}#GetSystemUpdateID"',
      'User-Agent':f'FredPlayer-Integrated-Lab/{VERSION}'})
    with urllib.request.urlopen(req,timeout=8) as r: resp=r.read()
    env=ET.fromstring(resp)
    for e in env.iter():
        if _local(e.tag) in ('id','systemupdateid') and (e.text or '').strip():
            return (e.text or '').strip()
    return ''

def _album_row_from_container(c, artist_id='', artist_name=''):
    """Construit une ligne d'album en ne chargeant les détails que pour un nouvel album."""
    d=album_details(c['id'])
    raw_date=c.get('date') or d.get('date','')
    date_key=_date_key(raw_date)
    return {'id':c['id'],'title':c.get('title') or d.get('title',''),'art':c.get('art') or d.get('art',''),
            'year':date_key[0],'date':raw_date,'date_key':date_key,'artist':d.get('artist',''),
            'artist_id':artist_id,'artist_name':artist_name or d.get('artist','')}

def _track_signature(tracks):
    """Signature légère du contenu d'un album : total + nombre de pistes par disque."""
    per_disc={}
    for t in tracks or []:
        disc=_num(t.get('disc'),0)
        if not disc:
            disc,_,encoded=decode_ca_track_number(t.get('track'))
            if not encoded: disc=1
        per_disc[disc]=per_disc.get(disc,0)+1
    return (len(tracks or []),tuple(sorted(per_disc.items())))

def watch_recent_album(album_id,title=''):
    """Surveille temporairement un album nouvellement découvert jusqu'à stabilisation."""
    try:
        d=STATE['nav_cache'].get(('album_details',album_id)) or album_details(album_id)
        sig=_track_signature(d.get('tracks',[]))
    except Exception:
        sig=(0,())
    with STATE['recent_album_lock']:
        STATE['recent_album_watch'][str(album_id)]={
            'title':title or str(album_id),'signature':sig,'stable':0,
            'next_check':time.time()+30.0,'created':time.time()
        }
    print(f"[Bibliothèque] Scan nouvel album : {title or album_id} — {sig[0]} piste(s)")

def _update_album_rows_from_details(album_id,d):
    """Répercute discrètement les détails rafraîchis dans les caches d'affichage."""
    raw_date=d.get('date',''); date_key=_date_key(raw_date)
    for k,rows in list(STATE['nav_cache'].items()):
        if not isinstance(rows,list): continue
        changed=False
        for r in rows:
            if isinstance(r,dict) and str(r.get('id',''))==str(album_id):
                if d.get('title'): r['title']=d['title']
                if d.get('art'): r['art']=d['art']
                if d.get('artist'): r['artist']=d['artist']
                if raw_date:
                    r['date']=raw_date; r['date_key']=date_key; r['year']=date_key[0]
                changed=True
        if changed and isinstance(k,tuple) and k and k[0]=='all_albums':
            if len(k)>1 and k[1]=='chrono':
                rows.sort(key=lambda x:(x.get('date_key',(9999,12,31)),x.get('title','').casefold(),x.get('artist_name','').casefold()))
            elif len(k)>1 and k[1]=='alpha':
                rows.sort(key=lambda x:(x.get('title','').casefold(),x.get('artist_name','').casefold()))

def check_recent_albums():
    """Rebrowsage ciblé des albums récents : 3 contrôles stables à 30 s d'intervalle."""
    now=time.time()
    with STATE['recent_album_lock']:
        todo=[(aid,dict(w)) for aid,w in STATE['recent_album_watch'].items() if now>=w.get('next_check',0)]
    for aid,w in todo:
        try:
            # IMPORTANT : invalider seulement cet album, jamais toute la bibliothèque.
            STATE['nav_cache'].pop(('album_details',aid),None)
            d=album_details(aid)
            sig=_track_signature(d.get('tracks',[]))
            old=w.get('signature',(0,()))
            if sig!=old:
                stable=0
                print(f"[Bibliothèque] {w.get('title',aid)} : {old[0]} -> {sig[0]} piste(s) — mise à jour")
                _update_album_rows_from_details(aid,d)
                # Les regroupements virtuels peuvent afficher cet album : on les reconstruit au prochain accès.
                for k in list(STATE['nav_cache']):
                    if k==('artists','albumartist') or (isinstance(k,tuple) and k and k[0]=='albums_albumartist'):
                        STATE['nav_cache'].pop(k,None)
            else:
                stable=int(w.get('stable',0))+1
                print(f"[Bibliothèque] contrôle album {w.get('title',aid)} : stable {stable}/3 ({sig[0]} piste(s))")
            with STATE['recent_album_lock']:
                cur=STATE['recent_album_watch'].get(aid)
                if cur is None: continue
                if stable>=3:
                    STATE['recent_album_watch'].pop(aid,None)
                    print(f"[Bibliothèque] album stabilisé : {w.get('title',aid)} — {sig[0]} piste(s)")
                else:
                    cur['signature']=sig; cur['stable']=stable; cur['next_check']=time.time()+30.0
            save_library_index()
        except Exception as e:
            print(f"[Bibliothèque] contrôle album impossible — {w.get('title',aid)} : {e!r}")
            with STATE['recent_album_lock']:
                if aid in STATE['recent_album_watch']:
                    STATE['recent_album_watch'][aid]['next_check']=time.time()+30.0

def incremental_refresh_library():
    """Actualise uniquement les nouveautés détectables sans purger les caches persistants.
    Le parcours UPnP reste léger : artistes + conteneurs albums ; les FLAC ne sont ouverts
    que pour les albums réellement nouveaux.
    """
    if STATE.get('library_refreshing'):
        return {'ok':False,'busy':True}
    STATE['library_refreshing']=True
    STATE['library_refresh_error']=''
    added_albums=0; added_artists=0; removed_albums=0
    try:
        root_id=find_artists_root()
        fresh_artists=[e for e in soap_browse_rich(STATE['ca_ip'],root_id) if e['kind']=='container']
        fresh_artists.sort(key=lambda x:x.get('title','').casefold())
        old_artists=STATE['nav_cache'].get(('artists','trackartist'),[])
        old_artist_ids={a.get('id','') for a in old_artists}
        added_artists=sum(1 for a in fresh_artists if a.get('id','') not in old_artist_ids)
        STATE['nav_cache'][('artists','trackartist')]=fresh_artists

        # Si le mur global a déjà été construit, on l'entretient finement. Sinon on
        # se contente de mettre à jour la liste Artistes ; le premier affichage fera le reste.
        global_alpha=STATE['nav_cache'].get(('all_albums','alpha'))
        global_chrono=STATE['nav_cache'].get(('all_albums','chrono'))
        if global_alpha is not None:
            known_by_pair={(r.get('artist_id',''),r.get('id','')):r for r in global_alpha}
            current_pairs=set()
            new_rows=[]
            for artist in fresh_artists:
                aid=artist.get('id',''); aname=artist.get('title','')
                if not aid: continue
                try:
                    containers=[e for e in soap_browse_rich(STATE['ca_ip'],aid)
                                if e['kind']=='container' and not is_all_albums_label(e.get('title',''))]
                except Exception as e:
                    print('[Refresh incrémental] artiste ignoré:',aname,repr(e)); continue
                rows=[]
                for c in containers:
                    pair=(aid,c.get('id','')); current_pairs.add(pair)
                    old=known_by_pair.get(pair)
                    if old is not None:
                        rows.append(old); continue
                    try:
                        row=_album_row_from_container(c,aid,aname)
                        rows.append(row); new_rows.append(row); added_albums+=1
                        # Prépare immédiatement ALBUMARTIST pour le nouvel album seulement.
                        direct_albumartist(c.get('id',''))
                        watch_recent_album(c.get('id',''),c.get('title',''))
                    except Exception as e:
                        print('[Refresh incrémental] nouvel album ignoré:',c.get('title',''),repr(e))
                STATE['nav_cache'][('albums',aid)]=rows

            removed_pairs=set(known_by_pair)-current_pairs
            removed_albums=len(removed_pairs)
            merged=[r for pair,r in known_by_pair.items() if pair in current_pairs] + new_rows
            merged.sort(key=lambda x:(x.get('title','').casefold(),x.get('artist_name','').casefold()))
            STATE['nav_cache'][('all_albums','alpha')]=merged
            if global_chrono is not None:
                chrono=list(merged)
                chrono.sort(key=lambda x:(x.get('date_key',(9999,12,31)),x.get('title','').casefold(),x.get('artist_name','').casefold()))
                STATE['nav_cache'][('all_albums','chrono')]=chrono

            # Les regroupements virtuels dépendent potentiellement des nouveaux albums.
            for k in list(STATE['nav_cache']):
                if k==('artists','albumartist') or (isinstance(k,tuple) and k and k[0]=='albums_albumartist'):
                    STATE['nav_cache'].pop(k,None)
            # Reconstruit le mur AlbumArtist uniquement s'il avait déjà été utilisé.
            if added_albums or removed_albums or added_artists:
                get_albumartist_groups()

        STATE['library_last_refresh']=time.time()
        STATE['library_refresh_generation']+=1
        save_library_index()
        print(f"[Refresh incrémental] +{added_albums} album(s), +{added_artists} artiste(s), -{removed_albums} album(s)")
        return {'ok':True,'added_albums':added_albums,'added_artists':added_artists,'removed_albums':removed_albums}
    except Exception as e:
        STATE['library_refresh_error']=repr(e)
        print('[Refresh incrémental] erreur:',repr(e))
        return {'ok':False,'error':repr(e)}
    finally:
        STATE['library_refreshing']=False

def library_background_monitor():
    """Surveillance réellement discrète : SystemUpdateID à 60 s + albums récents à 30 s."""
    time.sleep(8)
    last_system_poll=0.0
    while STATE.get('running',True):
        now=time.time()
        # Les contrôles ciblés sont minuscules : ils peuvent vivre indépendamment du gros scan.
        # On les diffère seulement pendant une préparation/lecture Gapless sensible.
        if not (STATE.get('mode')=='gapless' and not STATE.get('stopped',True)):
            with STATE['library_lock']:
                check_recent_albums()
        if STATE.get('source_type') in ('local','smb'):
            time.sleep(5);continue
        if now-last_system_poll>=60.0 or last_system_poll==0.0:
            last_system_poll=now
            try:
                with STATE['library_lock']:
                    cur=get_system_update_id()
                    prev=STATE.get('library_update_id')
                if prev in (None,''):
                    STATE['library_update_id']=cur
                    print('[Bibliothèque] SystemUpdateID :',cur,'(initial)')
                elif cur!=prev:
                    print(f'[Bibliothèque] changement détecté : {prev} -> {cur}')
                    # Le scan structurel reste différé pendant le Gapless actif.
                    if STATE.get('mode')=='gapless' and not STATE.get('stopped',True):
                        pass
                    else:
                        with STATE['library_lock']:
                            r=incremental_refresh_library()
                        if r.get('ok'):
                            STATE['library_update_id']=cur
                            save_library_index()
            except Exception as e:
                print('[Bibliothèque] polling impossible:',repr(e))
        time.sleep(5)

def soap_browse_rich(ca_ip,object_id):
    url,service_type=_library_source_endpoint()
    body=('<?xml version="1.0"?>'
      '<s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/" '
      's:encodingStyle="http://schemas.xmlsoap.org/soap/encoding/"><s:Body>'
      f'<u:Browse xmlns:u="{service_type}"><ObjectID>{html.escape(str(object_id))}</ObjectID>'
      '<BrowseFlag>BrowseDirectChildren</BrowseFlag><Filter>*</Filter><StartingIndex>0</StartingIndex>'
      '<RequestedCount>0</RequestedCount><SortCriteria></SortCriteria></u:Browse></s:Body></s:Envelope>').encode()
    req=urllib.request.Request(url,data=body,method='POST',headers={
      'Content-Type':'text/xml; charset="utf-8"','SOAPACTION':f'"{service_type}#Browse"',
      'User-Agent':f'FredPlayer-Integrated-Lab/{VERSION}'})
    with urllib.request.urlopen(req,timeout=10) as r: resp=r.read()
    env=ET.fromstring(resp)
    result=next((e.text or '' for e in env.iter() if e.tag.endswith('Result')),None)
    if result is None: raise RuntimeError('Browse sans Result')
    didl=ET.fromstring(result); out=[]
    for el in list(didl):
        res=el.find('{*}res'); ex=_extract_extra(el)
        def first(*names,default=''):
            for n in names:
                if ex.get(n): return ex[n]
            return default
        out.append({'kind':el.tag.split('}')[-1],'id':el.attrib.get('id',''),
          'title':first('title',default='(sans titre)'),'artist':first('artist'),
          'album':first('album'),'albumartist':first('albumartist','artist'),'art':urllib.parse.urljoin(url,first('albumarturi')),
          'url':urllib.parse.urljoin(url,(res.text or '').strip()) if res is not None else '',
          'duration':res.attrib.get('duration','') if res is not None else '',
          'sample_frequency':res.attrib.get('sampleFrequency','') if res is not None else '',
          'bits_per_sample':res.attrib.get('bitsPerSample','') if res is not None else '',
          'size':res.attrib.get('size','') if res is not None else '',
          'protocol_info':res.attrib.get('protocolInfo','') if res is not None else '',
          'date':first('date','year'),'genre':first('genre'),
          'track':first('originaltracknumber','tracknumber','track'),
          'disc':first('discnumber','originaldiscnumber','partofset','disc'),'extra':ex})
    return out

def _num(v,default=0):
    m=re.search(r'\d+',str(v or ''))
    return int(m.group()) if m else default

def decode_ca_track_number(raw_track):
    # Fallback CA1000T : DXXX = disque D, piste XXX.
    n=_num(raw_track,0)
    if 1001 <= n <= 9999:
        disc=n//1000
        track=n%1000
        if 1 <= disc <= 9 and 1 <= track <= 999:
            return disc,track,True
    return 0,n,False

def _year(v):
    m=re.search(r'(19|20)\d{2}',str(v or ''))
    return int(m.group()) if m else 9999

def _date_key(v):
    """Clé chronologique robuste : AAAA, MM, JJ.
    Accepte 2024, 2024-06-21, 2024 - 06 - 21, 2024/06/21, etc.
    """
    s=str(v or '').strip()
    m=re.search(r'((?:19|20)\d{2})(?:\D+(\d{1,2}))?(?:\D+(\d{1,2}))?',s)
    if not m:
        return (9999,12,31)
    y=int(m.group(1))
    mo=int(m.group(2)) if m.group(2) else 12
    d=int(m.group(3)) if m.group(3) else 31
    if not 1 <= mo <= 12: mo=12
    if not 1 <= d <= 31: d=31
    return (y,mo,d)

def is_all_albums_label(title):
    """Détecte les pseudo-conteneurs UPnP de type All Albums."""
    s=(title or "").strip().casefold()
    s=re.sub(r'[^a-zà-ÿ0-9]+',' ',s).strip()
    return (
        s in ("all album","all albums","tous les albums","tous albums")
        or s.startswith("all albums ")
        or s.startswith("all album ")
    )

def find_artists_root():
    if STATE.get('artists_root_id'): return STATE['artists_root_id']
    # CA1000T expose ARTISTS directement. Gerbera le place typiquement sous Audio.
    # Parcours volontairement limité à 3 niveaux pour rester rapide et éviter de scanner les albums.
    queue=[('0',0)]
    seen={'0'}
    fallback=None
    while queue:
        oid,depth=queue.pop(0)
        try: rows=soap_browse_rich(STATE['ca_ip'],oid)
        except Exception as e:
            print('[Bibliothèque] exploration conteneur impossible:',oid,repr(e)); continue
        containers=[e for e in rows if e.get('kind')=='container']
        for e in containers:
            title=(e.get('title') or '').strip().casefold()
            if title in ('artists','artistes','artist'):
                STATE['artists_root_id']=e['id']; return e['id']
            if fallback is None and 'artist' in title:
                fallback=e.get('id')
        if depth<2:
            # Ne descendre que dans des conteneurs de classification plausibles.
            preferred=[e for e in containers if (e.get('title') or '').strip().casefold() in ('audio','music','musique','library','bibliothèque','bibliotheque')]
            if not preferred and depth==0: preferred=containers[:12]
            for e in preferred:
                eid=e.get('id','')
                if eid and eid not in seen:
                    seen.add(eid);queue.append((eid,depth+1))
    if fallback:
        STATE['artists_root_id']=fallback; return fallback
    raise RuntimeError(f"Conteneur ARTISTS introuvable sur {STATE.get('active_source_name','le MediaServer')}")

def find_albumartists_root():
    """Cherche la vraie catégorie ALBUMARTIST du serveur, si elle est publiée.

    Important : ne jamais confondre 'Artistes' et 'Artistes de l’album'.
    Aucun parcours des pistes et aucun enrichissement à cette étape.
    """
    key=('native_albumartists_root',)
    if key in STATE['nav_cache']:
        return STATE['nav_cache'][key]
    queue=[('0',0)]
    seen={'0'}
    root=None
    names={'album artists','album artist','albumartists','artistes de l’album',
           "artistes de l'album",'artistes des albums','album-artists'}
    while queue and root is None:
        oid,depth=queue.pop(0)
        try:
            children=soap_browse_rich(STATE['ca_ip'],oid)
        except Exception as e:
            print('[UPnP] recherche AlbumArtist:',oid,repr(e))
            continue
        containers=[c for c in children if c.get('kind')=='container']
        for c in containers:
            label=' '.join((c.get('title') or '').casefold().split())
            if label in names:
                root=c.get('id')
                break
        if root is not None:
            break
        if depth<2:
            parents=[c for c in containers if (c.get('title') or '').strip().casefold()
                     in ('audio','music','musique','library','bibliothèque','bibliotheque')]
            if depth==0 and not parents: parents=containers[:12]
            for c in parents:
                cid=c.get('id')
                if cid and cid not in seen:
                    seen.add(cid)
                    queue.append((cid,depth+1))
    STATE['nav_cache'][key]=root
    print('[UPnP] racine Artistes de l’album native :',root or 'absente')
    return root


def native_albumartist_groups():
    """Conserve le véritable objectID pour entrer dans les albums de l'artiste."""
    key=('artists','albumartist_native')
    if key in STATE['nav_cache']:
        return STATE['nav_cache'][key]
    root=find_albumartists_root()
    if not root:
        return None
    arr=[dict(e) for e in soap_browse_rich(STATE['ca_ip'],root)
         if e.get('kind')=='container' and e.get('id')]
    for row in arr:
        row['native_albumartist_id']=row['id']
        row['id']='albumartist:'+str(row['title'])
    arr.sort(key=lambda x:x.get('title','').casefold())
    STATE['nav_cache'][key]=arr
    STATE['nav_cache'][('albumartist_native_ids',)]= {
        row['title'].casefold():row['native_albumartist_id'] for row in arr}
    print('[UPnP] Artistes de l’album natifs :',len(arr))
    return arr


def get_track_artists():
    key=('artists','trackartist')
    if STATE.get('source_type') in ('local','smb') and key not in STATE['nav_cache']: return []
    if key in STATE['nav_cache']:return STATE['nav_cache'][key]
    arr=[e for e in soap_browse_rich(STATE['ca_ip'],find_artists_root()) if e['kind']=='container']
    arr.sort(key=lambda x:x['title'].casefold()); STATE['nav_cache'][key]=arr; return arr

def _load_albumartist_cache():
    try:
        d=json.loads(active_albumartist_cache_file().read_text(encoding="utf-8"))
        return d if isinstance(d,dict) else {}
    except Exception:
        return {}

def _save_albumartist_cache(d):
    try:
        active_albumartist_cache_file().parent.mkdir(parents=True,exist_ok=True)
        active_albumartist_cache_file().write_text(json.dumps(d,ensure_ascii=False,indent=2),encoding="utf-8")
    except Exception as e:
        print("[AlbumArtist] cache non écrit:",repr(e))

def _normalise_albumartist_values(value, fallback=''):
    """Retourne une liste dédupliquée d'AlbumArtist.
    APK_040 accepte les anciens caches (chaîne simple) et les nouveaux caches (liste).
    """
    vals=[]
    raw=value
    if isinstance(raw,(list,tuple)):
        parts=raw
    elif raw is None:
        parts=[]
    else:
        parts=[raw]
    for part in parts:
        v=str(part or '').strip()
        if v and v.casefold() not in {x.casefold() for x in vals}:
            vals.append(v)
    fb=str(fallback or '').strip()
    if not vals and fb:
        vals=[fb]
    return vals


def direct_albumartists(album_id, force_refresh=False):
    """Retourne toutes les valeurs ALBUMARTIST connues pour un album.

    Local/SMB : les valeurs ont déjà été lues par le bridge lors du scan.
    UPnP/CA1000T : MP3F lit seulement le début d'un FLAC (Range HTTP), une piste
    suffit normalement, puis conserve la liste dans un cache persistant.

    Un cache 039 sous forme de chaîne simple est volontairement considéré comme
    ancien : il reste utilisable immédiatement mais le worker 040 le ré-enrichira
    en arrière-plan afin de découvrir d'éventuelles valeurs supplémentaires.
    """
    if STATE.get('source_type') in ('local','smb'):
        d=STATE['nav_cache'].get(('album_details',album_id)) or {}
        vals=_tag_people_values(d.get('albumartists'),d.get('albumartist'))
        if vals:return vals
        for t in d.get('tracks',[]):
            vals=_tag_people_values(t.get('albumartists'),t.get('albumartist') or t.get('artist'))
            if vals:return vals
        return _normalise_albumartist_values(d.get('artist'))
    try:
        cache=_load_albumartist_cache()
        direct_key='album:'+str(album_id)
        cached=cache.get(direct_key)
        # Les listes sont le format 040 et signifient « enrichissement effectué ».
        if not force_refresh and isinstance(cached,list):
            vals=_normalise_albumartist_values(cached)
            if vals:return vals
        d=album_details(album_id)
        tracks=[t for t in d.get('tracks',[]) if t.get('url')]
        if not tracks:
            return _normalise_albumartist_values(cached)
        candidates=tracks[:3]
        first=candidates[0]
        raw='|'.join([STATE.get('ca_ip',''),str(album_id),first.get('url',''),str(first.get('size',''))])
        ck=hashlib.sha1(raw.encode('utf-8','ignore')).hexdigest()
        if not force_refresh and isinstance(cache.get(ck),list):
            vals=_normalise_albumartist_values(cache.get(ck))
            cache[direct_key]=vals;_save_albumartist_cache(cache)
            return vals
        values=[];metadata_read_ok=False
        for t in candidates:
            url=t.get('url','')
            if '.flac' not in url.lower():continue
            try:
                _si,blocks,_f=fetch_metadata(url)
                metadata_read_ok=True
                comments=parse_vorbis_comments(blocks)
                for key in ('ALBUMARTIST','ALBUM ARTIST','ALBUM_ARTIST'):
                    for raw_value in (comments.get(key) or []):
                        v=str(raw_value or '').strip()
                        if v and v.casefold() not in {x.casefold() for x in values}:
                            values.append(v)
                if values:break
            except Exception as e:
                print(f"[AlbumArtist] lecture impossible — {t.get('title','')} — {e!r}")
        if not metadata_read_ok:
            print(f"[AlbumArtist] lecture différée — {d.get('title','')} (aucun FLAC lisible pour l'instant)")
            return _normalise_albumartist_values(cached)
        cache[ck]=values;cache[direct_key]=values;_save_albumartist_cache(cache)
        if values:
            print(f"[AlbumArtist] direct FLAC — {d.get('title','')} => {' | '.join(values)}")
        else:
            print(f"[AlbumArtist] absent du FLAC — {d.get('title','')}")
        return values
    except Exception as e:
        print('[AlbumArtist] erreur:',repr(e));return []


def direct_albumartist(album_id):
    """Compatibilité avec le reste du moteur : renvoie le premier AlbumArtist."""
    vals=direct_albumartists(album_id)
    return vals[0] if vals else ''


def _albumartist_groups_from_rows(source_rows):
    """Construit le mur AlbumArtist sans déclencher de lecture réseau coûteuse."""
    groups={};cache=_load_albumartist_cache() if STATE.get('source_type') not in ('local','smb') else {}
    seen=set()
    for a in source_rows:
        aid=a.get('id','')
        if not aid or aid in seen:continue
        seen.add(aid)
        if STATE.get('source_type') in ('local','smb'):
            vals=_tag_people_values(a.get('albumartists'),a.get('albumartist') or a.get('artist') or a.get('artist_name'))
        else:
            vals=_normalise_albumartist_values(cache.get('album:'+str(aid)),a.get('artist') or a.get('artist_name'))
        for name in vals:
            k=name.casefold();g=groups.setdefault(k,{'id':'albumartist:'+name,'title':name,'art':a.get('art','')})
            if not g.get('art') and a.get('art'):g['art']=a['art']
    return sorted(groups.values(),key=lambda x:x['title'].casefold())


def _albumartist_enrichment_worker(source_generation):
    """APK_040 : enrichit ALBUMARTIST en arrière-plan, une piste par album.
    Le mur existant reste utilisable pendant tout le travail.
    """
    if STATE.get('source_type') in ('local','smb'):return
    if STATE.get('albumartist_enrich_running'):return
    STATE['albumartist_enrich_running']=True
    try:
        rows=[];seen=set()
        for a in all_albums('alpha'):
            aid=a.get('id','')
            if aid and aid not in seen:seen.add(aid);rows.append(a)
        STATE['albumartist_enrich_total']=len(rows);STATE['albumartist_enrich_done']=0
        cache=_load_albumartist_cache()
        for idx,a in enumerate(rows,1):
            if source_generation!=STATE.get('source_generation'):break
            aid=a.get('id','')
            # Un tableau = déjà enrichi par 040. Une chaîne = vieux cache 039 à revisiter.
            if not isinstance(cache.get('album:'+str(aid)),list):
                direct_albumartists(aid,force_refresh=True)
                cache=_load_albumartist_cache()
            STATE['albumartist_enrich_done']=idx
            # Rester discret pendant une lecture Gapless active.
            if STATE.get('mode')=='gapless' and not STATE.get('stopped',True):time.sleep(.15)
            else:time.sleep(.02)
        # Publication atomique logique : on invalide seulement les vues dérivées.
        with STATE['library_lock']:
            STATE['nav_cache'].pop(('artists','albumartist'),None)
            for k in list(STATE['nav_cache']):
                if isinstance(k,tuple) and k and k[0]=='albums_albumartist':STATE['nav_cache'].pop(k,None)
            try:save_library_index()
            except Exception as e:print('[AlbumArtist] sauvegarde enrichissement impossible:',repr(e))
        print(f"[AlbumArtist] enrichissement terminé : {STATE.get('albumartist_enrich_done',0)} album(s)")
    except Exception as e:
        print('[AlbumArtist] enrichissement arrière-plan impossible:',repr(e))
    finally:
        STATE['albumartist_enrich_running']=False


def start_albumartist_enrichment():
    if STATE.get('source_type') in ('local','smb') or STATE.get('albumartist_enrich_running'):return
    threading.Thread(target=_albumartist_enrichment_worker,args=(STATE.get('source_generation'),),name='mp3f-albumartist-enrich',daemon=True).start()

def _load_albumyear_cache():
    try:
        d=json.loads(active_albumyear_cache_file().read_text(encoding="utf-8"))
        return d if isinstance(d,dict) else {}
    except Exception:
        return {}

def _save_albumyear_cache(d):
    try:
        active_albumyear_cache_file().parent.mkdir(parents=True,exist_ok=True)
        active_albumyear_cache_file().write_text(json.dumps(d,ensure_ascii=False,indent=2),encoding="utf-8")
    except Exception as e:
        print("[AlbumYear] cache non écrit:",repr(e))

def _year_from_tag_value(value):
    s=str(value or '').strip()
    if not s:
        return ''
    m=re.search(r'(?<!\d)(?:19|20)\d{2}(?!\d)',s)
    return m.group(0) if m else ''

def direct_album_year(album_id, details=None):
    if STATE.get('source_type') in ('local','smb'):
        d=details if isinstance(details,dict) else (STATE['nav_cache'].get(('album_details',album_id)) or {})
        y=d.get('year',9999)
        return str(y) if str(y).isdigit() and int(y)<9999 else _year_from_tag_value(d.get('date',''))
    """Lit DATE/YEAR directement dans les commentaires Vorbis d'un FLAC de l'album.
    Utilisé seulement lorsque l'année UPnP est absente. Le résultat est mis en cache.
    """
    try:
        cache=_load_albumyear_cache()
        direct_key='album:'+str(album_id)
        if direct_key in cache:
            return str(cache.get(direct_key) or '')
        d=details if isinstance(details,dict) else album_details(album_id)
        tracks=[t for t in d.get('tracks',[]) if t.get('url')]
        if not tracks:
            cache[direct_key]=''; _save_albumyear_cache(cache); return ''
        value=''
        for t in tracks[:3]:
            url=t.get('url','')
            if '.flac' not in url.lower():
                continue
            try:
                _si,blocks,_f=fetch_metadata(url)
                comments=parse_vorbis_comments(blocks)
                for key in ('DATE','YEAR','ORIGINALDATE','ORIGINAL YEAR','ORIGINAL_YEAR'):
                    for raw in (comments.get(key) or []):
                        value=_year_from_tag_value(raw)
                        if value:
                            break
                    if value:
                        break
                if value:
                    break
            except Exception as e:
                print(f"[AlbumYear] lecture impossible — {t.get('title','')} — {e!r}")
        cache[direct_key]=value
        _save_albumyear_cache(cache)
        if value:
            print(f"[AlbumYear] direct FLAC — {d.get('title','')} => {value}")
        else:
            print(f"[AlbumYear] absent du FLAC — {d.get('title','')}")
        return value
    except Exception as e:
        print('[AlbumYear] erreur:',repr(e))
        return ''

def _load_albumgenre_cache():
    try:
        d=json.loads(active_albumgenre_cache_file().read_text(encoding="utf-8"))
        return d if isinstance(d,dict) else {}
    except Exception:
        return {}

def _save_albumgenre_cache(d):
    try:
        active_albumgenre_cache_file().parent.mkdir(parents=True,exist_ok=True)
        active_albumgenre_cache_file().write_text(json.dumps(d,ensure_ascii=False,indent=2),encoding="utf-8")
    except Exception as e:
        print("[AlbumGenre] cache non écrit:",repr(e))

def direct_album_genres(album_id, details=None):
    if STATE.get('source_type') in ('local','smb'):
        d=details if isinstance(details,dict) else (STATE['nav_cache'].get(('album_details',album_id)) or {})
        return list(d.get('genres') or _genres_from_tracks(d.get('tracks',[])))
    """Lit GENRE directement dans les commentaires Vorbis des FLAC de l'album.
    Aucun accès Internet. Le résultat est mis en cache par source UPnP.
    """
    try:
        cache=_load_albumgenre_cache()
        direct_key='album:'+str(album_id)
        cached=cache.get(direct_key)
        if isinstance(cached,list) and cached:
            return [str(x).strip() for x in cached if str(x).strip()]
        d=details if isinstance(details,dict) else album_details(album_id)
        tracks=[t for t in d.get('tracks',[]) if t.get('url')]
        if not tracks:
            return []
        genres=[]
        metadata_read_ok=False
        # Trois pistes suffisent dans l'immense majorité des albums, tout en couvrant
        # les rares fichiers dont le premier titre serait mal taggé.
        for t in tracks[:3]:
            url=t.get('url','')
            if '.flac' not in url.lower():
                continue
            try:
                _si,blocks,_f=fetch_metadata(url)
                metadata_read_ok=True
                comments=parse_vorbis_comments(blocks)
                vals=[]
                for key in ('GENRE','STYLE'):
                    vals.extend(comments.get(key) or [])
                for raw in vals:
                    for v in re.split(r'\s*[;/|]\s*',str(raw or '')):
                        v=v.strip()
                        if v and v.casefold() not in [x.casefold() for x in genres]:
                            genres.append(v)
            except Exception as e:
                print(f"[AlbumGenre] lecture impossible — {t.get('title','')} — {e!r}")
        if not metadata_read_ok:
            print(f"[AlbumGenre] lecture différée — {d.get('title','')} (aucun FLAC lisible pour l'instant)")
            return []
        cache[direct_key]=genres
        _save_albumgenre_cache(cache)
        if genres:
            print(f"[AlbumGenre] direct FLAC — {d.get('title','')} => {', '.join(genres)}")
        else:
            print(f"[AlbumGenre] absent du FLAC — {d.get('title','')}")
        return genres
    except Exception as e:
        print('[AlbumGenre] erreur:',repr(e))
        return []

def get_albumartist_groups():
    """Privilégie les dossiers natifs UPnP, puis l'ancien regroupement de secours."""
    if STATE.get('source_type') not in ('local','smb'):
        native=native_albumartist_groups()
        if native is not None:
            return native
    if STATE.get('source_type') in ('local','smb') and ('artists','albumartist') not in STATE['nav_cache']:return []
    key=('artists','albumartist')
    if key in STATE['nav_cache']:
        # Même avec un vieux cache 039, l'UI reste instantanée et l'enrichissement démarre discrètement.
        start_albumartist_enrichment()
        return STATE['nav_cache'][key]
    source_rows=all_albums('alpha')
    arr=_albumartist_groups_from_rows(source_rows)
    STATE['nav_cache'][key]=arr
    print(f"[Bibliothèque] Artistes de l'album immédiats : {len(arr)}")
    start_albumartist_enrichment()
    return arr

def get_artists(grouping='albumartist'):
    return get_track_artists() if grouping=='artist' else get_albumartist_groups()

def get_albums_for_albumartist(name):
    if STATE.get('source_type') not in ('local','smb'):
        native=native_albumartist_groups()
        if native is not None:
            original_id=STATE['nav_cache'].get(('albumartist_native_ids',),{}).get(name.casefold())
            if original_id:
                return get_albums_for_artist(original_id)
            return []
    key=('albums_albumartist',name.casefold())
    if STATE.get('source_type') in ('local','smb') and key not in STATE['nav_cache']:return []
    if key in STATE['nav_cache']:return STATE['nav_cache'][key]
    rows=[];seen=set();target=name.strip().casefold()
    for a in all_albums('alpha'):
        aid=a.get('id','')
        if not aid or aid in seen:continue
        vals=direct_albumartists(aid)
        if not vals:vals=_normalise_albumartist_values(a.get('artist'))
        if target not in {x.casefold() for x in vals}:continue
        seen.add(aid);row=dict(a);row['albumartists']=vals;rows.append(row)
    STATE['nav_cache'][key]=rows
    return rows

def album_details(album_id):
    key=('album_details',album_id)
    if STATE.get('source_type') in ('local','smb') and key not in STATE['nav_cache']: return {'id':album_id,'tracks':[],'art':'','year':9999,'date':'','date_key':(9999,12,31),'title':'','artist':''}
    if key in STATE['nav_cache']:return STATE['nav_cache'][key]
    entries=soap_browse_rich(STATE['ca_ip'],album_id); tracks=[e for e in entries if e['kind']=='item' and e['url']]
    art=next((x['art'] for x in tracks if x['art']),'')
    dates=[x.get('date','') for x in tracks if x.get('date','')]
    raw_date=min(dates,key=_date_key) if dates else ''
    date_key=_date_key(raw_date)
    year=date_key[0]
    title=next((x['album'] for x in tracks if x['album']),''); artist=next((x['albumartist'] or x['artist'] for x in tracks if x['albumartist'] or x['artist']),'')
    d={'id':album_id,'tracks':tracks,'art':art,'year':year,'date':raw_date,'date_key':date_key,'title':title,'artist':artist}; STATE['nav_cache'][key]=d; return d

def _genres_from_tracks(tracks):
    """Extrait les genres présents dans les tags locaux des pistes, sans accès Internet."""
    genres=[]
    for t in tracks or []:
        g=t.get('genre') or (t.get('extra') or {}).get('genre') or ''
        vals=g if isinstance(g,(list,tuple)) else re.split(r'\s*[;/|]\s*',str(g or ''))
        for v in vals:
            v=str(v or '').strip()
            if v and v.casefold() not in [x.casefold() for x in genres]:
                genres.append(v)
    return genres


def _virtual_album_from_tracks(artist_id, parent_id, album_name, tracks):
    """Construit un album virtuel quand un MediaServer mélange plusieurs tags ALBUM
    dans le même conteneur. Aucun fichier n'est modifié : on ne fait que normaliser
    la vue MP3F et, surtout, la liste envoyée au moteur Gapless.
    """
    album_name=(album_name or '(sans album)').strip()
    seed='|'.join((str(STATE.get('active_source_key','')),str(artist_id),str(parent_id),album_name.casefold()))
    vid='virtual-album:'+hashlib.sha1(seed.encode('utf-8','ignore')).hexdigest()[:20]
    art=next((x.get('art','') for x in tracks if x.get('art')),'')
    dates=[x.get('date','') for x in tracks if x.get('date','')]
    raw_date=min(dates,key=_date_key) if dates else ''
    date_key=_date_key(raw_date)
    artist=next((x.get('albumartist') or x.get('artist') for x in tracks if x.get('albumartist') or x.get('artist')),'')
    genres=_genres_from_tracks(tracks)
    d={'id':vid,'tracks':list(tracks),'art':art,'year':date_key[0],'date':raw_date,
       'date_key':date_key,'title':album_name,'artist':artist,'genres':genres,'virtual':True,'parent_id':parent_id}
    STATE['nav_cache'][('album_details',vid)]=d
    return {'id':vid,'title':album_name,'art':art,'year':date_key[0],'date':raw_date,
            'date_key':date_key,'artist':artist,'genres':genres,'virtual':True,'parent_id':parent_id}


def _split_mixed_album_tracks(artist_id,parent_id,tracks):
    """Retourne des albums virtuels si plusieurs valeurs ALBUM sont présentes."""
    groups={}
    for t in tracks or []:
        name=(t.get('album') or '').strip()
        if not name:
            continue
        groups.setdefault(name.casefold(),{'name':name,'tracks':[]})['tracks'].append(t)
    if len(groups)<=1:
        return []
    print(f"[Bibliothèque] conteneur mixte détecté : {parent_id} -> {len(groups)} tags ALBUM")
    out=[]
    for g in groups.values():
        row=_virtual_album_from_tracks(artist_id,parent_id,g['name'],g['tracks'])
        print(f"[Bibliothèque]   ALBUM {g['name']!r} : {len(g['tracks'])} piste(s)")
        out.append(row)
    return out


def get_albums_for_artist(artist_id):
    key=('albums',artist_id)
    if STATE.get('source_type') in ('local','smb') and key not in STATE['nav_cache']: return []
    if key in STATE['nav_cache']:return STATE['nav_cache'][key]

    rows=soap_browse_rich(STATE['ca_ip'],artist_id)
    containers=[e for e in rows if e['kind']=='container' and not is_all_albums_label(e.get('title',''))]
    direct_items=[e for e in rows if e['kind']=='item' and e.get('url')]
    albums=[]

    # Certains serveurs (Jellyfin notamment) peuvent présenter un conteneur assez large
    # contenant des pistes de plusieurs albums. Si les items portent des tags ALBUM
    # distincts, MP3F reconstruit seulement la vue logique : un album par tag ALBUM.
    for c in containers:
        d=album_details(c['id'])
        split=_split_mixed_album_tracks(artist_id,c['id'],d.get('tracks',[]))
        if split:
            albums.extend(split)
            continue
        raw_date=c.get('date') or d.get('date','')
        date_key=_date_key(raw_date)
        year=date_key[0]
        if year==9999:
            direct_year=direct_album_year(c['id'],d)
            if direct_year and str(direct_year).isdigit():
                year=int(direct_year); date_key=(year,1,1); raw_date=str(year)
        albums.append({'id':c['id'],'title':c['title'] or d['title'],'art':c['art'] or d['art'],
                       'year':year,'date':raw_date,'date_key':date_key,'artist':d['artist']})

    # Fallback supplémentaire : quelques ContentDirectory exposent directement les pistes
    # sous l'artiste, sans niveau Album intermédiaire. Là encore, ALBUM devient la frontière.
    if not containers and direct_items:
        groups={}
        for t in direct_items:
            name=(t.get('album') or '(sans album)').strip()
            groups.setdefault(name.casefold(),{'name':name,'tracks':[]})['tracks'].append(t)
        if groups:
            print(f"[Bibliothèque] artiste {artist_id} : {len(groups)} album(s) reconstruits depuis les tags ALBUM")
            for g in groups.values():
                albums.append(_virtual_album_from_tracks(artist_id,artist_id,g['name'],g['tracks']))

    STATE['nav_cache'][key]=albums
    return albums

def sorted_albums(artist_id,mode):
    if str(artist_id).startswith('albumartist:'):
        albums=list(get_albums_for_albumartist(str(artist_id).split(':',1)[1]))
    else:
        albums=list(get_albums_for_artist(artist_id))
    print(f"[Tri albums] mode={mode.upper()}")
    for a in albums:
        print(f"[AlbumDiag] {a.get('title','')} | date brute={a.get('date','')!r} | clé={a.get('date_key',(9999,12,31))}")
    if mode=='alpha':
        albums.sort(key=lambda x:x['title'].casefold())
    else:
        albums.sort(key=lambda x:(x.get('date_key',(9999,12,31)),x['title'].casefold()))
    return albums

def all_albums(mode='alpha'):
    key=('all_albums',mode)
    if key in STATE['nav_cache']:
        return STATE['nav_cache'][key]
    albums=[]
    hydrated_years={}
    for artist in get_track_artists():
        aid=artist.get('id','')
        aname=artist.get('title','')
        if not aid:
            continue
        try:
            rows=get_albums_for_artist(aid)
        except Exception as e:
            print('[Albums globaux] artiste ignoré:',aname,repr(e))
            continue
        # Beta5.7 : les anciens index Beta5.6 pouvaient contenir des albums virtuels
        # sans leurs pistes détaillées. Dans ce cas les tags GENRE étaient perdus après
        # redémarrage. En mode Genres seulement, on reconstruit une fois la discographie
        # de l'artiste depuis le MediaServer, puis on persiste les genres dans l'index.
        if mode=='genres' and any(str(r.get('id','')).startswith('virtual-album:') and not r.get('genres') for r in rows):
            try:
                STATE['nav_cache'].pop(('albums',aid),None)
                rows=get_albums_for_artist(aid)
                print(f"[Genres] albums virtuels réhydratés pour {aname or aid}")
            except Exception as e:
                print('[Genres] réhydratation impossible:',aname,repr(e))
        for row in rows:
            # Beta5.6 : l'index persistant peut avoir été construit avant que l'année
            # directe FLAC ne soit connue. En mode chronologique, on hydrate donc ici
            # les seules lignes encore sans date, puis on répercute la valeur dans
            # l'index alphabétique persistant. Le titre de l'album n'est jamais utilisé
            # pour déduire l'année.
            if mode=='chrono':
                try:y=int(row.get('year') or 9999)
                except Exception:y=9999
                if y>=9999 and row.get('id'):
                    try:
                        d=STATE['nav_cache'].get(('album_details',row['id'])) or album_details(row['id'])
                        raw_date=row.get('date') or d.get('date','')
                        dk=_date_key(raw_date)
                        y=dk[0]
                        if y>=9999:
                            dy=direct_album_year(row['id'],d)
                            if str(dy).isdigit():
                                y=int(dy); raw_date=str(y); dk=(y,1,1)
                        if y<9999:
                            row['year']=y; row['date']=raw_date; row['date_key']=dk
                            hydrated_years[(aid,row.get('id',''))]=(y,raw_date,dk)
                    except Exception as e:
                        print('[Albums globaux] année non hydratée:',row.get('title',''),repr(e))
            x=dict(row)
            x['artist_id']=aid
            x['artist_name']=aname or x.get('artist','')
            # Les albums virtuels portent désormais directement leurs genres afin que
            # l'index persistant reste autonome après redémarrage. Pour les autres,
            # on continue à lire les tags locaux via les détails de l'album.
            if x.get('genres'):
                x['genres']=list(x.get('genres') or [])
            else:
                # Le CA1000T n'expose pas toujours GENRE dans son DIDL-Lite.
                # En mode Genres, on lit donc directement les commentaires Vorbis FLAC,
                # exactement comme pour DATE/YEAR et ALBUMARTIST.
                if mode=='genres':
                    try:
                        d=STATE['nav_cache'].get(('album_details',x.get('id',''))) or album_details(x.get('id',''))
                        x['genres']=direct_album_genres(x.get('id',''),d)
                    except Exception:
                        x['genres']=[]
                else:
                    try:x['genres']=_album_filter_context(x).get('genres',[])
                    except Exception:x['genres']=[]
            row['genres']=list(x.get('genres') or [])
            albums.append(x)
    if mode=='chrono':
        def _global_chrono_key(x):
            try:y=int(x.get('year') or 9999)
            except Exception:y=9999
            dk=x.get('date_key') or (y,12,31)
            try:dk=tuple(int(v) for v in dk[:3])
            except Exception:dk=(y,12,31)
            if y<9999:dk=(y,dk[1] if len(dk)>1 else 1,dk[2] if len(dk)>2 else 1)
            return (dk,x.get('title','').casefold(),x.get('artist_name','').casefold())
        albums.sort(key=_global_chrono_key)

        # Synchronise aussi le mur alpha chargé depuis library_index.json afin que
        # l'année hydratée survive au prochain redémarrage de MP3F.
        if hydrated_years:
            alpha=STATE['nav_cache'].get(('all_albums','alpha'))
            if alpha is not None:
                for a in alpha:
                    k=(a.get('artist_id',''),a.get('id',''))
                    if k in hydrated_years:
                        y,raw_date,dk=hydrated_years[k]
                        a['year']=y; a['date']=raw_date; a['date_key']=dk
            save_library_index()
            print(f"[Tri albums globaux] {len(hydrated_years)} année(s) hydratée(s) pour le mode chronologique")
    else:
        albums.sort(key=lambda x:(x.get('title','').casefold(),x.get('artist_name','').casefold()))
    STATE['nav_cache'][key]=albums
    if mode in ('alpha','genres'): save_library_index()
    return albums


def load_filters():
    try:
        d=json.loads(FILTER_PREFS_FILE.read_text(encoding='utf-8'))
        rows=d.get('filters',[]) if isinstance(d,dict) else []
    except Exception:
        rows=[]
    out=[]
    for f in rows:
        if not isinstance(f,dict): continue
        mode=str(f.get('mode','include')).lower(); typ=str(f.get('type','artist')).lower()
        if mode not in ('include','exclude') or typ not in ('artist','trackartist','albumartist','genre','year'): continue
        # Compatibilité Beta5.0/5.2a : l'ancien type 'artist' désignait en pratique ALBUMARTIST.
        if typ=='artist': typ='albumartist'
        if typ=='year':
            try:y0=int(f.get('from')) if str(f.get('from','')).strip() else None
            except:y0=None
            try:y1=int(f.get('to')) if str(f.get('to','')).strip() else None
            except:y1=None
            if y0 is None and y1 is None: continue
            if y0 is not None and y1 is not None and y0>y1:y0,y1=y1,y0
            out.append({'mode':mode,'type':'year','from':y0,'to':y1})
        else:
            vals=[]
            for v in f.get('values',[]) or []:
                v=str(v or '').strip()
                if v and v.casefold() not in [x.casefold() for x in vals]: vals.append(v)
            if vals: out.append({'mode':mode,'type':typ,'values':vals})
    return out

def save_filters(rows):
    FILTER_PREFS_FILE.parent.mkdir(parents=True,exist_ok=True)
    FILTER_PREFS_FILE.write_text(json.dumps({'filters':rows,'updated':time.time()},ensure_ascii=False,indent=2),encoding='utf-8')
    return rows

def _album_filter_context(row):
    aid=str((row or {}).get('id',''))
    d=album_details(aid) if aid else {'tracks':[]}

    # ARTIST = interprète(s) réellement porté(s) par les pistes.
    trackartists=[]
    for t in d.get('tracks',[]) or []:
        v=str(t.get('artist') or '').strip()
        if v and v.casefold() not in [x.casefold() for x in trackartists]:
            trackartists.append(v)
    if not trackartists:
        for v in ((row or {}).get('artist'),(row or {}).get('artist_name'),d.get('artist')):
            v=str(v or '').strip()
            if v and v.casefold() not in [x.casefold() for x in trackartists]:
                trackartists.append(v)

    # ALBUMARTIST = artiste de l'album / regroupement de la discographie.
    albumartists=[]
    try:
        aa=direct_albumartist(aid) if aid else ''
    except Exception:
        aa=''
    candidates=[aa]
    for t in d.get('tracks',[]) or []:
        candidates.append(t.get('albumartist') or '')
    for v in candidates:
        v=str(v or '').strip()
        if v and v.casefold() not in [x.casefold() for x in albumartists]:
            albumartists.append(v)
    if not albumartists:
        # Bibliothèques sans ALBUMARTIST explicite : repli sur le regroupement connu.
        for v in (d.get('artist'),(row or {}).get('artist_name'),(row or {}).get('artist')):
            v=str(v or '').strip()
            if v and v.casefold() not in [x.casefold() for x in albumartists]:
                albumartists.append(v)

    genres=[]
    for t in d.get('tracks',[]) or []:
        g=t.get('genre') or (t.get('extra') or {}).get('genre') or ''
        vals=g if isinstance(g,(list,tuple)) else re.split(r'\s*[;/|]\s*',str(g or ''))
        for v in vals:
            v=str(v or '').strip()
            if v and v.casefold() not in [x.casefold() for x in genres]:genres.append(v)
    year=(row or {}).get('year',d.get('year',9999))
    try:year=int(year)
    except:year=9999
    return {'trackartists':trackartists,'albumartists':albumartists,'genres':genres,'year':year}

def album_matches_filters(row,filters=None):
    filters=load_filters() if filters is None else filters
    if not filters:return True
    ctx=_album_filter_context(row);trackartist_cf={x.casefold() for x in ctx['trackartists']};albumartist_cf={x.casefold() for x in ctx['albumartists']};genre_cf={x.casefold() for x in ctx['genres']}
    for f in filters:
        typ=f.get('type');mode=f.get('mode','include');matched=False
        if typ=='trackartist':matched=bool(trackartist_cf & {str(x).casefold() for x in f.get('values',[])})
        elif typ in ('albumartist','artist'):matched=bool(albumartist_cf & {str(x).casefold() for x in f.get('values',[])})
        elif typ=='genre':matched=bool(genre_cf & {str(x).casefold() for x in f.get('values',[])})
        elif typ=='year':
            y=ctx['year'];lo=f.get('from');hi=f.get('to');matched=(y!=9999 and (lo is None or y>=lo) and (hi is None or y<=hi))
        if mode=='include' and not matched:return False
        if mode=='exclude' and matched:return False
    return True

def filter_metadata():
    albumartists=sorted({str(x.get('title','')).strip() for x in get_albumartist_groups() if str(x.get('title','')).strip()},key=str.casefold)
    trackartists=set();genres=set();years=[]
    for a in all_albums('alpha'):
        y=a.get('year')
        try:y=int(y)
        except:y=9999
        if y!=9999:years.append(y)
        try:d=album_details(a.get('id',''))
        except Exception:continue
        for t in d.get('tracks',[]) or []:
            av=str(t.get('artist') or '').strip()
            if av: trackartists.add(av)
            g=t.get('genre') or (t.get('extra') or {}).get('genre') or ''
            vals=g if isinstance(g,(list,tuple)) else re.split(r'\s*[;/|]\s*',str(g or ''))
            for v in vals:
                v=str(v or '').strip()
                if v:genres.add(v)
    return {'trackartists':sorted(trackartists,key=str.casefold),'albumartists':albumartists,'genres':sorted(genres,key=str.casefold),'year_min':min(years) if years else None,'year_max':max(years) if years else None}

def compute_library_stats(force=False):
    cached=STATE.get('library_stats_cache')
    if cached and not force:return dict(cached)
    STATE['library_stats_scanning']=True
    STATE['library_stats_progress']={'done':0,'total':0,'phase':'structure'}
    try:
        with STATE['library_lock']:
            albumartists=get_albumartist_groups();artists=get_artists('artist');albums=all_albums('alpha')
            total=len(albums);STATE['library_stats_progress']={'done':0,'total':total,'phase':'tracks'}
            tracks=0;genres=set()
            for i,a in enumerate(albums,1):
                try:d=album_details(a.get('id',''))
                except Exception:d={}
                rows=d.get('tracks',[]) or [];tracks+=len(rows)
                for t in rows:
                    g=t.get('genre') or (t.get('extra') or {}).get('genre') or ''
                    vals=g if isinstance(g,(list,tuple)) else re.split(r'\s*[;/|]\s*',str(g or ''))
                    for v in vals:
                        v=str(v or '').strip()
                        if v:genres.add(v)
                STATE['library_stats_progress']={'done':i,'total':total,'phase':'tracks'}
            out={'albumartists':len(albumartists),'artists':len(artists),'albums':len(albums),'tracks':tracks,'genres':len(genres),'calculated_at':time.time()}
            STATE['library_stats_cache']=dict(out);return out
    finally:
        STATE['library_stats_scanning']=False;STATE['library_stats_progress']={'done':0,'total':0,'phase':'idle'}

def artist_cover(artist_id,mode):
    if STATE.get('source_type') in ('local','smb') and not str(artist_id).startswith('albumartist:'):
        rows=get_albums_for_artist(artist_id)
        if mode=='chrono': rows=sorted(rows,key=lambda x:(x.get('date_key',(9999,12,31)),x.get('title','').casefold()))
        else: rows=sorted(rows,key=lambda x:x.get('title','').casefold())
        return next((x.get('art','') for x in rows if x.get('art')),'')
    if str(artist_id).startswith('albumartist:'):
        name=str(artist_id).split(':',1)[1]
        rows=get_albums_for_albumartist(name)
        # APK_042 : pour une NOUVELLE vignette, privilégier un album où cet
        # AlbumArtist apparaît seul. Ainsi un disque collaboratif à deux
        # ALBUMARTIST ne donne pas automatiquement la même image aux deux artistes
        # si l'un d'eux possède déjà une identité visuelle propre dans la bibliothèque.
        target=name.strip().casefold()
        solo=[]
        for row in rows:
            vals=_tag_people_values(row.get('albumartists'),row.get('albumartist') or row.get('artist'))
            if len(vals)==1 and vals[0].strip().casefold()==target:
                solo.append(row)
        candidates=solo or rows
        if mode=='chrono':
            candidates=sorted(candidates,key=lambda x:(x.get('date_key',(9999,12,31)),x.get('title','').casefold()))
        else:
            candidates=sorted(candidates,key=lambda x:x.get('title','').casefold())
        return next((x.get('art','') for x in candidates if x.get('art')),'')
    # Le mur Artistes n'a besoin que d'UNE pochette. Éviter de charger les détails
    # de tous les albums d'un artiste lorsque le MediaServer donne déjà assez
    # d'informations dans les conteneurs (titre/date/pochette).
    key=f"{artist_id}|{mode}"
    cached=STATE["artist_cover_cache"].get(key)
    if cached:return cached

    containers=[e for e in soap_browse_rich(STATE['ca_ip'],artist_id)
                if e['kind']=='container'
                and not is_all_albums_label(e.get('title',''))]
    if not containers:return ''

    if mode=='alpha':
        candidates=sorted(containers,key=lambda x:x['title'].casefold())
    else:
        # Sur le CA1000T, beaucoup d'albums portent déjà l'année dans leur titre.
        # Si toutes les années sont déterminables depuis le conteneur, aucune
        # exploration complète de discographie n'est nécessaire.
        years=[_year((c.get('date') or '')+' '+(c.get('title') or '')) for c in containers]
        if all(y<9999 for y in years):
            candidates=[c for _,c in sorted(zip(years,containers),key=lambda z:(z[0],z[1]['title'].casefold()))]
        else:
            # Fallback exact : seulement pour les artistes dont l'ordre chrono
            # ne peut pas être déduit des conteneurs.
            albums=sorted_albums(artist_id,mode)
            art=next((a['art'] for a in albums if a['art']),'')
            if art:
                with STATE["artist_cover_lock"]:
                    STATE["artist_cover_cache"][key]=art; save_artist_cover_cache()
            return art

    # Inspecter les albums dans l'ordre seulement jusqu'à trouver une pochette.
    for c in candidates:
        art=c.get('art') or ''
        if not art:
            try:art=album_details(c['id']).get('art','')
            except Exception:art=''
        if art:
            with STATE["artist_cover_lock"]:
                STATE["artist_cover_cache"][key]=art; save_artist_cover_cache()
            return art
    return ''
def choose_album(ca_ip):
    oid="0"; stack=[]
    while True:
        entries=soap_browse(ca_ip,oid); tracks=[e for e in entries if e["kind"]=="item" and e["url"]]
        print(f"\n[Browse] ObjectID={oid}")
        for i,e in enumerate(entries,1):
            mark="[D]" if e["kind"]=="container" else "[T]"; extra=""
            if e["artist"]:extra+=" — "+e["artist"]
            if e["album"]:extra+=" / "+e["album"]
            print(f"{i:3d}. {mark} {e['title']}{extra}")
        if tracks: print(f"\nG = Ouvrir cet album dans FredPlayer ({len(tracks)} pistes)")
        print("Numéro | b=retour | q=quitter")
        a=input("> ").strip().lower()
        if a=="q": return None,None
        if a=="b":
            if stack: oid=stack.pop()
            continue
        if a=="g" and tracks: return oid,tracks
        try:e=entries[int(a)-1]
        except:continue
        if e["kind"]=="container":
            stack.append(oid); oid=e["id"]


def parse_vorbis_comments(blocks):
    """Extrait les commentaires Vorbis d'une liste de blocs FLAC.
    Le bloc type 4 utilise des longueurs uint32 little-endian.
    """
    comments={}
    for _last,typ,data in blocks:
        if typ!=4:
            continue
        try:
            pos=0
            if len(data)<8:
                continue
            vendor_len=int.from_bytes(data[pos:pos+4],"little");pos+=4
            pos+=vendor_len
            if pos+4>len(data):
                continue
            count=int.from_bytes(data[pos:pos+4],"little");pos+=4
            for _ in range(count):
                if pos+4>len(data):break
                n=int.from_bytes(data[pos:pos+4],"little");pos+=4
                if pos+n>len(data):break
                raw=data[pos:pos+n];pos+=n
                s=raw.decode("utf-8","replace")
                if "=" not in s:continue
                k,v=s.split("=",1)
                comments.setdefault(k.strip().upper(),[]).append(v)
        except Exception as e:
            print("[Paroles] commentaire Vorbis illisible:",repr(e))
    return comments

def lyrics_from_comments(comments):
    # Picard / Vorbis utilisent généralement LYRICS.
    # On accepte aussi plusieurs variantes courantes.
    preferred=(
        "PAROLES",
        "LYRICS",
        "UNSYNCEDLYRICS",
        "UNSYNCED LYRICS",
        "UNSYNCED_LYRICS",
        "LYRIC",
        "TEXT",
    )
    for key in preferred:
        vals=comments.get(key) or []
        for v in vals:
            if v and v.strip():
                return v.strip(),key

    # Certaines applis ajoutent un suffixe/langue au nom du champ.
    for k,vals in comments.items():
        ku=k.upper()
        if ku.startswith("LYRICS") or ku.startswith("UNSYNCEDLYRICS"):
            for v in vals:
                if v and v.strip():
                    return v.strip(),k
    return "", ""

def lyrics_cache_key(item):
    raw="|".join([
        # APK_044 : nouvelle génération de cache afin de ne pas conserver les
        # faux "unsupported/error" produits par les URI content:// locales.
        "lyrics-cache-v3",
        str(item.get("url","")),
        str(item.get("size","")),
        str(item.get("duration","")),
        str(item.get("title","")),
    ])
    return hashlib.sha1(raw.encode("utf-8","ignore")).hexdigest()

def lyrics_cache_path(item):
    return LYRICS_CACHE_ROOT/(lyrics_cache_key(item)+".json")

def _read_external_lyrics(item):
    """Best effort: same-basename .lrc/.txt when direct file or HTTP access exists.
    DLNA opaque resource URLs and Android SAF sibling paths aren't enumerable here.
    Never guess a network URL from an opaque DLNA resource identifier.
    """
    url=str(item.get('url') or item.get('uri') or '').strip()
    if not url: return None
    split=urllib.parse.urlsplit(url)
    if split.scheme in ('http','https'):
        if not split.path.lower().endswith('.flac'):return None
        base=split.path[:-5]
        for ext in ('.lrc','.txt'):
            remote=urllib.parse.urlunsplit((split.scheme,split.netloc,base+ext,split.query,''))
            try:
                req=urllib.request.Request(remote,headers={'User-Agent':f'Virtuoso/{VERSION}'})
                with urllib.request.urlopen(req,timeout=4) as resp:
                    if int(resp.headers.get('Content-Length','0') or '0')>512*1024:continue
                    content=resp.read(512*1024+1)
                if len(content)>512*1024:continue
                text=content.decode('utf-8-sig',errors='replace').strip()
                if text:return {'lyrics':text,'source':'external','tag':ext,'status':'ok'}
            except Exception:continue
    elif split.scheme=='file':
        path=Path(urllib.request.url2pathname(split.path))
        if path.suffix.lower()!='.flac':return None
        for ext in ('.lrc','.txt'):
            candidate=path.with_suffix(ext)
            try:
                if candidate.is_file() and candidate.stat().st_size<=512*1024:
                    text=candidate.read_text(encoding='utf-8-sig').strip()
                    if text:return {'lyrics':text,'source':'external','tag':ext,'status':'ok'}
            except Exception:continue
    return None

def get_embedded_lyrics(item):
    """Retourne les paroles intégrées au FLAC, avec cache persistant."""
    LYRICS_CACHE_ROOT.mkdir(parents=True,exist_ok=True)
    cp=lyrics_cache_path(item)

    if cp.exists():
        try:
            cached=json.loads(cp.read_text(encoding="utf-8"))
            if cached.get('status')=='ok' and cached.get('lyrics'):
                print(f"[Paroles] cache HIT — {item.get('title','')}")
                return cached
        except Exception:
            try:cp.unlink()
            except:pass

    url=str(item.get("url","") or "")
    file_name=str(item.get("file_name","") or "")
    mime=str(item.get("mime","") or "").lower()
    # Une URI Android content:// ne contient pas nécessairement le nom du fichier.
    # Ne pas conclure "unsupported" sur l'URI seule : utiliser aussi file_name/mime.
    looks_flac=(
        ".flac" in url.lower()
        or file_name.lower().endswith(".flac")
        or mime in ("audio/flac","audio/x-flac")
        or _is_flac_item(item)
    )
    if not looks_flac:
        result={"lyrics":"","source":"none","tag":"","status":"unsupported"}
    else:
        try:
            metadata_url=url
            if url.lower().startswith("smb://"):
                bridge=_android_smb_bridge()
                if bridge is None: raise RuntimeError("Pont SMB Android indisponible")
                local_path=str(bridge.materializeSmbUrlPriority(url, str(file_name or item.get("title") or "track.flac")) if hasattr(bridge,'materializeSmbUrlPriority') else bridge.materializeSmbUrl(url, str(file_name or item.get("title") or "track.flac")))
                metadata_url=Path(local_path).resolve().as_uri()
                print(f"[Paroles] SMB depuis cache local — {item.get('title','')} — {local_path}")
            elif url.lower().startswith("content://"):
                bridge=_android_local_bridge()
                if bridge is None: raise RuntimeError("Pont local Android indisponible")
                local_path=str(bridge.materializeContentUri(url, str(file_name or item.get("title") or "track.flac")))
                metadata_url=Path(local_path).resolve().as_uri()
                print(f"[Paroles] Locale Android depuis cache local — {item.get('title','')} — {local_path}")
            _si,blocks,_f=fetch_metadata(metadata_url)
            comments=parse_vorbis_comments(blocks)
            lyrics,tag=lyrics_from_comments(comments)
            if lyrics:
                print(f"[Paroles] trouvées — {item.get('title','')} — tag {tag} — {len(lyrics)} caractères")
                result={"lyrics":lyrics,"source":"embedded","tag":tag,"status":"ok"}
            else:
                print(f"[Paroles] absentes — {item.get('title','')}")
                result={"lyrics":"","source":"none","tag":"","status":"missing"}
        except Exception as e:
            print(f"[Paroles] erreur — {item.get('title','')} — {e!r}")
            result={"lyrics":"","source":"none","tag":"","status":"error","error":repr(e)}

    if result.get('status') != 'ok':
        external=_read_external_lyrics(item)
        if external:result=external

    # APK_046 : un échec technique SMB/local est transitoire. Ne jamais le
    # figer dans le cache comme s'il signifiait "pas de paroles".
    if result.get('status')=='ok':
        try:
            cp.write_text(json.dumps(result,ensure_ascii=False),encoding="utf-8")
        except Exception as e:
            print("[Paroles] cache non écrit:",repr(e))
    else:
        try:
            if cp.exists(): cp.unlink()
        except Exception: pass
    return result

def fetch_metadata(url):
    # Certains serveurs (notamment le CA1000T) ignorent parfois l'en-tête Range
    # et renvoient le fichier complet. Ne jamais faire r.read() sans limite ici :
    # une simple lecture de STREAMINFO pouvait alors télécharger des dizaines ou
    # centaines de Mio et retarder le démarrage Gapless de plusieurs dizaines de
    # secondes. On borne strictement ce que MP3F lit, même si le serveur répond 200.
    for size in (64*1024,256*1024,1024*1024,4*1024*1024):
        req=urllib.request.Request(url,headers={"Range":f"bytes=0-{size-1}",
                                               "User-Agent":f"FredPlayer-Integrated-Lab/{VERSION}"})
        with urllib.request.urlopen(req,timeout=10) as r:
            data=r.read(size)
        try:
            si,blocks,_=stitch.parse_metadata(data)
            return si,blocks,stitch.streaminfo_fields(si)
        except Exception:pass
    raise RuntimeError("STREAMINFO distant illisible")

def global_metadata(si,blocks,total_samples):
    n=bytearray(si); x=int.from_bytes(n[10:18],"big")
    n[10:18]=((x & ~0xfffffffff)|total_samples).to_bytes(8,"big"); n[18:34]=b"\x00"*16
    kept=[(typ,data) for _last,typ,data in blocks if typ not in (0,3)]
    allb=[(0,bytes(n))]+kept; out=bytearray(b"fLaC")
    for i,(typ,data) in enumerate(allb):
        out.append((0x80 if i==len(allb)-1 else 0)|typ); out+=len(data).to_bytes(3,"big"); out+=data
    return bytes(out)

def _stream_key_for_uri(uri):
    return hashlib.sha1(str(uri or '').encode('utf-8','ignore')).hexdigest()[:28]

def _register_stream_file(uri,path,expected_size=0,progressive=False):
    key=_stream_key_for_uri(uri)
    STATE.setdefault('local_stream_files',{})[key]=str(path)
    STATE.setdefault('local_stream_meta',{})[key]={'expected_size':int(expected_size or 0),'progressive':bool(progressive),'uri':str(uri or '')}
    return key

def _purge_smb_stream_cache(keep_indices=None):
    """Purge only files registered as SMB playback cache.

    During playback keep a small sliding window around the current track; on
    STOP/Purge remove everything. This deliberately does not touch local
    content:// materializations which may belong to another source.
    """
    keep=set()
    if keep_indices is not None:
        for i in keep_indices:
            try:
                if 0 <= int(i) < len(STATE.get('items',[])):
                    u=str(STATE['items'][int(i)].get('url') or '')
                    if u.lower().startswith('smb://'): keep.add(_stream_key_for_uri(u))
            except Exception: pass
    files=STATE.setdefault('local_stream_files',{})
    for key,fp in list(files.items()):
        # SMB stream-cache files live in mp3f_smb_stream; leave other sources alone.
        if 'mp3f_smb_stream' not in str(fp):
            continue
        if key in keep:
            continue
        try: Path(fp).unlink(missing_ok=True)
        except Exception as e: print('[SMB cache] purge impossible:',repr(e))
        files.pop(key,None)
        STATE.setdefault('local_stream_meta',{}).pop(key,None)

def _smb_prefetch_worker(generation,current_index):
    STATE['smb_prefetch_running']=True
    STATE['smb_prefetch_index']=current_index
    STATE['smb_prefetch_error']=''
    try:
        bridge=_android_smb_bridge()
        if bridge is None: return
        # N+1 and N+2: SMB is no longer in the real-time playback path.
        for j in (current_index+1,current_index+2):
            if generation != STATE.get('normal_generation') or STATE.get('mode')!='normal': break
            if not (0 <= j < len(STATE.get('items',[]))): continue
            it=STATE['items'][j]; uri=str(it.get('url') or '')
            if not uri.lower().startswith('smb://'): continue
            name=str(it.get('file_name') or it.get('title') or f'track-{j+1}.flac')
            try:
                path=str(bridge.materializeSmbUrl(uri,name))
                _register_stream_file(uri,path)
                print(f"[SMB cache] piste {j+1:02d} prête — {it.get('title','')}")
            except Exception as e:
                STATE['smb_prefetch_error']=repr(e)
                print(f"[SMB cache] préchargement piste {j+1:02d} impossible:",repr(e))
                break
    finally:
        STATE['smb_prefetch_running']=False
        STATE['smb_prefetch_index']=None

def _start_smb_prefetch(current_index,generation):
    if not (0 <= current_index < len(STATE.get('items',[]))): return
    if not str(STATE['items'][current_index].get('url') or '').lower().startswith('smb://'): return
    threading.Thread(target=_smb_prefetch_worker,args=(generation,current_index),daemon=True,name='MP3F-SMB-prefetch').start()

def _local_item_stream_url(item, playback_priority=False):
    """Prépare un fichier local/SMB pour qu'un renderer UPnP puisse le lire en HTTP.

    APK_043 : pour la piste SMB demandée explicitement par l'utilisateur, on utilise
    une copie prioritaire. Le scanner SMB reste vivant en arrière-plan mais cède
    momentanément l'I/O réseau à la piste demandée. Les préchargements N+1/N+2
    conservent la copie normale, afin de ne pas affamer durablement l'indexation.
    """
    uri=str(item.get('uri') or item.get('url') or '')
    name=str(item.get('file_name') or item.get('title') or 'track.flac')
    if uri.startswith('smb://'):
        bridge=_android_smb_bridge()
        if bridge is None: raise RuntimeError('Accès SMB indisponible hors APK Android')
        expected_size=0; progressive=False
        if playback_priority and hasattr(bridge,'startSmbProgressiveStream'):
            info=json.loads(str(bridge.startSmbProgressiveStream(uri,name)))
            path=str(info.get('path') or '')
            expected_size=int(info.get('size') or 0)
            progressive=not bool(info.get('complete'))
            if not path: raise RuntimeError('Flux SMB progressif indisponible')
        elif playback_priority and hasattr(bridge,'materializeSmbUrlPriority'):
            path=str(bridge.materializeSmbUrlPriority(uri,name))
        else:
            path=str(bridge.materializeSmbUrl(uri,name))
    elif uri.startswith('content://'):
        bridge=_android_local_bridge()
        if bridge is None: raise RuntimeError('Accès au fichier local indisponible hors APK Android')
        path=str(bridge.materializeContentUri(uri,name))
    else:
        return item.get('url') or uri
    key=_register_stream_file(uri,path,locals().get('expected_size',0),locals().get('progressive',False))
    target=STATE.get('renderer_ip') or STATE.get('source_ip') or '127.0.0.1'
    host=local_ip_for(target)
    safe_name=urllib.parse.quote(name,safe='')
    return f"http://{host}:{FREDPLAYER_PORT}/local-stream/{key}/{safe_name}"

def _mime_for_item(item):
    m=str(item.get('mime') or '').strip()
    if m.startswith('audio/'): return m
    n=str(item.get('file_name') or item.get('url') or '').lower()
    if n.endswith('.flac'): return 'audio/flac'
    if n.endswith('.mp3'): return 'audio/mpeg'
    if n.endswith('.wav') or n.endswith('.wave'): return 'audio/wav'
    if n.endswith('.m4a') or n.endswith('.aac'): return 'audio/mp4'
    if n.endswith('.ogg') or n.endswith('.oga') or n.endswith('.opus'): return 'audio/ogg'
    return 'application/octet-stream'

def avsoap(action,inner):
    url,service_type=_renderer_endpoint()
    body=('<?xml version="1.0"?><s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/" '
          's:encodingStyle="http://schemas.xmlsoap.org/soap/encoding/"><s:Body>'
          f'<u:{action} xmlns:u="{service_type}">{inner}</u:{action}>'
          '</s:Body></s:Envelope>').encode()
    req=urllib.request.Request(url,data=body,method="POST",headers={
      "Content-Type":'text/xml; charset="utf-8"',"SOAPACTION":f'"{service_type}#{action}"'})
    try:
        with urllib.request.urlopen(req,timeout=5) as r:return r.read()
    except Exception as e:
        print(f"[Renderer SOAP] {STATE.get('renderer_name','?')} {action} -> {url} : {e!r}")
        raise

def _android_audio_bridge():
    try:
        from java import jclass
        return jclass('fr.fredbottaro.ultimateaudio.AndroidAudioBridge')
    except Exception:return None

def _android_audio_status():
    bridge=_android_audio_bridge()
    if bridge is None:return {'state':'STOPPED','completed':False,'position_ms':0}
    try:return json.loads(str(bridge.statusJson()))
    except Exception:return {'state':'STOPPED','completed':False,'position_ms':0}

def _volume_service():
    full=_selected_renderer_full()
    if not full:return None
    return next((svc for svc in full.get('services',[]) if 'RenderingControl' in svc.get('service_type','')),None)

def _renderer_volume(action,value=None):
    svc=_volume_service()
    if not svc:raise RuntimeError('Renderer sans service RenderingControl accessible')
    st=svc['service_type']
    extra=f'<DesiredVolume>{int(value)}</DesiredVolume>' if value is not None else ''
    inner=f'<InstanceID>0</InstanceID><Channel>Master</Channel>{extra}'
    xml=('<?xml version="1.0"?><s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/" '
         's:encodingStyle="http://schemas.xmlsoap.org/soap/encoding/"><s:Body>'
         f'<u:{action} xmlns:u="{st}">{inner}</u:{action}></s:Body></s:Envelope>').encode()
    req=urllib.request.Request(svc['control_url'],data=xml,method='POST',headers={'Content-Type':'text/xml; charset="utf-8"','SOAPACTION':f'"{st}#{action}"'})
    with urllib.request.urlopen(req,timeout=3) as resp:return resp.read()

def get_audio_volume():
    if STATE.get('audio_engine')=='virtuoso' and STATE.get('audio_output')=='android':
        return {'available':False,'type':'usb_native','message':'Volume numérique fixe : 0 dB'}
    if STATE.get('audio_output')=='android':
        bridge=_android_audio_bridge()
        if bridge is None:return {'available':False,'error':'Pont Android indisponible'}
        return {'available':True,'value':int(bridge.getVolumePercent()),'type':'android'}
    try:
        root=ET.fromstring(_renderer_volume('GetVolume'))
        el=next((e for e in root.iter() if e.tag.rsplit('}',1)[-1]=='CurrentVolume'),None)
        if el is None:return {'available':False,'error':'Volume UPnP non communiqué'}
        return {'available':True,'value':int(el.text),'type':'renderer'}
    except Exception as e:return {'available':False,'error':str(e),'type':'renderer'}

def set_audio_volume(value):
    if STATE.get('audio_engine')=='virtuoso' and STATE.get('audio_output')=='android':
        raise RuntimeError('Volume USB natif fixe à 0 dB : utilise le DAC')
    value=max(0,min(100,int(value)))
    if STATE.get('audio_output')=='android':
        bridge=_android_audio_bridge()
        if bridge is None:raise RuntimeError('Pont Android indisponible')
        bridge.setVolumePercent(value)
    else:_renderer_volume('SetVolume',value)
    return get_audio_volume()

def choose_audio_output(output):
    if output=='renderer' and STATE.get('audio_engine')=='virtuoso':
        raise RuntimeError('Repasse sur Moteur Android dans Qualité audio avant Cast')
    if output not in ('android','renderer'):raise ValueError('Destination audio non reconnue')
    if output==STATE.get('audio_output'):
        save_upnp_prefs()
        return
    hard_stop()
    STATE['audio_output']=output
    save_upnp_prefs()
    # La sortie ne modifie jamais la source ni son catalogue.
    print('[Destination audio]',output)

# Native Virtuoso 0.855: deliberately keep the current source and queue intact.
# Only original content:// FLAC in a user-authorised local library is supported.
def _usb_engine_class():
    try:
        from java import jclass
        return jclass('fr.fredbottaro.ultimateaudio.UsbExclusiveSession')
    except Exception as exc:raise RuntimeError('Moteur USB natif indisponible sur cet appareil') from exc

def _usb_engine_status():
    try:return json.loads(str(_usb_engine_class().libraryQueueStatus()))
    except Exception as e:return {'ok':False,'running':False,'error':str(e)}

def choose_audio_engine(engine):
    if engine not in ('android','virtuoso'):raise ValueError('Moteur audio inconnu')
    if engine=='virtuoso':
        if STATE.get('audio_output')!='android':
            raise RuntimeError('Retourne à une destination locale avant de choisir Virtuoso')
        if STATE.get('source_type') not in ('local','upnp'):
            raise RuntimeError('Moteur Virtuoso : sélectionne une bibliothèque Locale ou DLNA (FLAC)')
        _usb_engine_class()  # Fail safely outside Android, rather than persisting a false mode.
    if STATE.get('audio_engine')!=engine:
        hard_stop()
        if STATE.get('audio_engine')=='virtuoso':
            deadline=time.monotonic()+8.0
            while _usb_engine_status().get('running') and time.monotonic()<deadline:
                time.sleep(.05)
            if _usb_engine_status().get('running'):
                raise RuntimeError('Le DAC se libère encore : réessaie dans quelques secondes')
        STATE['audio_engine']=engine
    save_upnp_prefs()
    return {'ok':True,'engine':engine}

def _is_flac_item(item):
    """DLNA may serve opaque URLs and descriptive titles, without a .flac suffix."""
    candidates=(item.get('file_name'),item.get('url'),item.get('uri'))
    if any(str(v or '').lower().split('?',1)[0].endswith('.flac') for v in candidates):
        return True
    mime=str(item.get('mime') or '').lower()
    protocol=str(item.get('protocol_info') or '').lower()
    codec=str(item.get('codec') or '').lower()
    return codec=='flac' or any(x in mime or x in protocol for x in ('audio/flac','audio/x-flac','audio/flac+','audio/vnd.flac'))

def _forget_remote_usb():
    try:
        import virtuoso_media_renderer
        virtuoso_media_renderer.forget_remote_usb()
    except ImportError:
        pass

def _start_usb_library(index):
    if STATE.get('source_type') not in ('local','upnp') or STATE.get('audio_output')!='android':
        raise RuntimeError('Virtuoso USB : source Locale ou DLNA nécessaire')
    if not (0<=index<len(STATE.get('items',[]))):raise RuntimeError('Piste absente de la bibliothèque')
    entries=[]
    for it in STATE['items']:
        uri=str(it.get('uri') or it.get('url') or '').strip()
        name=str(it.get('file_name') or it.get('title') or '').strip()
        if not uri.startswith(('content://','http://','https://')) or not _is_flac_item(it):
            raise RuntimeError('Virtuoso USB : seuls les FLAC locaux ou DLNA HTTP(S) sont pris en charge')
        entries.append({'uri':uri,'title':it.get('title') or name})
    _forget_remote_usb()
    bridge=_android_audio_bridge()
    if bridge:bridge.stop()  # Don't let Android's own playback mix alongside native USB.
    native=_usb_engine_class()
    if _usb_engine_status().get('running'):
        native.stopLibraryQueue()
        deadline=time.monotonic()+8.0
        while _usb_engine_status().get('running') and time.monotonic()<deadline:
            time.sleep(.05)
        if _usb_engine_status().get('running'):
            raise RuntimeError('Le DAC termine encore la lecture précédente : réessaie dans quelques secondes')
    ctx=_android_audio_bridge_context_0815()
    result=json.loads(str(native.startLibraryQueue(ctx,json.dumps(entries,ensure_ascii=False),int(index))))
    if not result.get('ok'):raise RuntimeError(result.get('error') or 'Démarrage USB refusé')
    STATE['mode']='normal';STATE['stopped']=False;STATE['selected_index']=index
    STATE['normal_index']=index;STATE['last_logical_index']=index
    STATE['vq_active_host']=None
    return {'preparing':True,'engine':'virtuoso','native':result}

def _usb_engine_snapshot():
    state=_usb_engine_status();running=bool(state.get('running'))
    if STATE.get('mode')=='gapless' and STATE.get('session'):
        sess=STATE['session']
        items=STATE.get('items') or []
        idx=max(0,min(current_logical_index(),len(items)-1)) if items else 0
        item=items[idx] if items else {}
        _,local,dur=logical_position() if items else (0,0,0)
        preparing=STATE.get('gapless_prepare_state')=='preparing'
        return {'active':running,'transport':('PAUSED_PLAYBACK' if state.get('paused') else
                ('PLAYING' if running else ('TRANSITIONING' if preparing else 'STOPPED'))),
            'index':idx,'count':len(items),'title':item.get('title',''),
            'artist':item.get('artist',''),'albumartist':item.get('albumartist') or item.get('artist',''),
            'album':item.get('album','') if STATE.get('album_id')=='__mp3f_playlist__' else STATE.get('album_title',''),
            'album_id':STATE.get('album_id',''),'art':item.get('art') or STATE.get('album_art',''),
            'mode':'gapless','pos':local,'duration':dur,
            'next_ready':running and idx+1<len(items),
            'audio_output':'android','audio_engine':'virtuoso','renderer_name':'DAC USB — Stitch',
            'native_bits':state.get('bits'),'native_rate_hz':state.get('rate_hz'),
            'usb_error':state.get('error',''),'usb_message':state.get('message',''),
            'gapless_prepare_state':STATE.get('gapless_prepare_state','idle'),
            'gapless_prepare_error':STATE.get('gapless_prepare_error',''),
            'gapless_prepare_seconds':max(0.0,time.time()-STATE.get('gapless_prepare_started',time.time())),
            **gapless_stitch_progress(),
            'gapless_cache_ready':bool(sess.done and not sess.error),
            'gapless_start_cached':STATE.get('gapless_start_cached',False),
            **(tech_for_ui(idx) if items else {})}
    items=STATE.get('items',[]);idx=max(0,min(int(state.get('index') or 0),max(0,len(items)-1)))
    it=items[idx] if items else {}
    dur=duration_for_ui(idx) if items else 0
    return {'active':running,'transport':('PAUSED_PLAYBACK' if state.get('paused') else ('PLAYING' if running else 'STOPPED')),
        'index':idx,'count':len(items),'title':it.get('title',''),'artist':it.get('artist',''),
        'albumartist':it.get('albumartist') or it.get('artist',''),
        'album':STATE.get('album_title') or it.get('album',''),'album_id':STATE.get('album_id',''),
        'art':STATE.get('album_art') or it.get('art',''),'mode':'normal',
        'pos':min(float(state.get('pos') or 0),max(0,float(dur or 0))),
        'duration':dur,'next_ready':running and idx+1<len(items),
        'audio_output':'android','audio_engine':'virtuoso','renderer_name':'DAC USB — Virtuoso',
        'native_bits':state.get('bits'),'native_rate_hz':state.get('rate_hz'),
        'usb_error':state.get('error',''),'usb_message':state.get('message',''),
        'gapless_prepare_state':'idle','gapless_cache_ready':False,'gapless_start_cached':False,
        **(tech_for_ui(idx) if items else {})}

# Experimental diagnostic counters (process lifetime, reset on app restart).
ANDROID_NATIVE_FALLBACKS = 0

def android_native_gapless_stats():
    if STATE.get('audio_output')!='android' or STATE.get('audio_engine')!='android' or STATE.get('mode')!='normal':
        return {}
    st=_android_audio_status()
    return {'native_prepare_count':int(st.get('prepare_count') or 0),
            'native_transition_count':int(st.get('transition_count') or 0),
            'native_prepare_failures':int(st.get('prepare_failure_count') or 0),
            'native_fallback_count':ANDROID_NATIVE_FALLBACKS}

def _android_normal_uri(item):
    """Resolve one track exactly as the existing normal Android path does."""
    uri=str(item.get('uri') or item.get('url') or '')
    if uri.startswith('smb://'):
        sb=_android_smb_bridge()
        if sb is None:raise RuntimeError('Pont SMB indisponible')
        uri=str(sb.materializeSmbUrlPriority(uri,str(item.get('file_name') or 'piste.flac')))
    if not uri:raise RuntimeError('URL audio absente')
    return uri

def _android_start_normal(index):
    if not (0<=index<len(STATE.get('items',[]))):return
    bridge=_android_audio_bridge()
    if bridge is None:raise RuntimeError('Lecteur Android indisponible')
    uri=_android_normal_uri(STATE['items'][index])
    old=STATE.get('session')
    if old:old.cancel()
    STATE['generation']+=1;STATE['normal_generation']+=1
    gen=STATE['normal_generation']
    STATE['normal_index']=index;STATE['selected_index']=index
    STATE['mode']='normal';STATE['last_logical_index']=index;STATE['stopped']=False
    try:bridge.play(uri)
    except Exception:
        STATE['stopped']=True
        raise
    threading.Thread(target=_android_normal_monitor,args=(gen,index),daemon=True,name='MP3F-android-autonext').start()

def _android_normal_monitor(gen,index):
    global ANDROID_NATIVE_FALLBACKS
    """Experimental: queue N+1 with setNextMediaPlayer; preserve normal fallback."""
    bridge=_android_audio_bridge()
    if bridge is None:return
    transition=int(_android_audio_status().get('transition_count') or 0)
    queued_for=-1
    while (STATE.get('running') and gen==STATE.get('normal_generation')
           and not STATE.get('stopped') and STATE.get('audio_output')=='android'
           and STATE.get('audio_engine')=='android' and STATE.get('mode')=='normal'):
        # Prepare only one next track. The decoder runs while the current track plays.
        if queued_for!=index and index+1<len(STATE.get('items',[])):
            queued_for=index
            try:
                uri=_android_normal_uri(STATE['items'][index+1])
                if not bool(bridge.prepareNext(uri)):
                    print('[Gapless natif Android] Préparation impossible, repli normal')
            except Exception as e:
                print('[Gapless natif Android] Préparation suivante:',repr(e))
        status=_android_audio_status()
        new_transition=int(status.get('transition_count') or 0)
        if new_transition>transition:
            # setNextMediaPlayer has already started the successor; don't call play().
            transition=new_transition
            index+=1
            if index>=len(STATE.get('items',[])):
                STATE['stopped']=True
                return
            STATE['normal_index']=index
            STATE['selected_index']=index
            STATE['last_logical_index']=index
            continue
        if status.get('completed'):
            if status.get('error'):
                print('[Lecteur Android]',status['error'])
                STATE['stopped']=True
            elif index+1<len(STATE['items']):
                ANDROID_NATIVE_FALLBACKS+=1
                print('[Gapless natif Android] Repli normal #',ANDROID_NATIVE_FALLBACKS)
                try:_android_start_normal(index+1)
                except Exception as e:
                    print('[Lecteur Android] piste suivante impossible:',repr(e));STATE['stopped']=True
            else:
                STATE['stopped']=True
            return
        time.sleep(.05)

def transport_state():
    if (STATE.get('audio_engine')=='virtuoso' and STATE.get('audio_output')=='android'
        and STATE.get('mode')=='gapless'):
        status=_usb_engine_status()
        return 'PAUSED_PLAYBACK' if status.get('paused') else ('PLAYING' if status.get('running') else 'STOPPED')
    if STATE.get('audio_output')=='android':return _android_audio_status().get('state','STOPPED')
    try:
        raw=avsoap("GetTransportInfo","<InstanceID>0</InstanceID>").decode("utf-8","replace")
        m=re.search(r"<CurrentTransportState>([^<]+)",raw); return m.group(1) if m else ""
    except:return ""

def position_seconds():
    if (STATE.get('audio_engine')=='virtuoso' and STATE.get('audio_output')=='android'
        and STATE.get('mode')=='gapless'):
        return float(_usb_engine_status().get('pos') or 0)
    if STATE.get('audio_output')=='android':return float(_android_audio_status().get('position_ms') or 0)/1000
    try:
        raw=avsoap("GetPositionInfo","<InstanceID>0</InstanceID>").decode("utf-8","replace")
        m=re.search(r"<RelTime>(\d+):(\d+):(\d+)</RelTime>",raw)
        if not m:return 0.0
        h,mi,s=map(int,m.groups()); return h*3600+mi*60+s
    except:return 0.0

def _hms_seconds(value):
    try:
        parts=[int(x) for x in str(value or '').split(':')]
        if len(parts)==3:return parts[0]*3600+parts[1]*60+parts[2]
    except:pass
    return 0.0

def external_renderer_snapshot():
    """État AVTransport courant, même si la lecture a été lancée par un autre Control Point."""
    try:
        st=transport_state()
        if st not in ('PLAYING','PAUSED_PLAYBACK','TRANSITIONING'):
            return None
        raw=avsoap("GetPositionInfo","<InstanceID>0</InstanceID>").decode("utf-8","replace")
        def grab(tag):
            m=re.search(r'<'+tag+r'>(.*?)</'+tag+r'>',raw,re.S)
            return html.unescape(m.group(1)).strip() if m else ''
        uri=grab('TrackURI'); meta=grab('TrackMetaData'); rel=grab('RelTime'); dur=grab('TrackDuration')
        title=artist=album=art=''
        if meta and meta!='NOT_IMPLEMENTED':
            try:
                root=ET.fromstring(meta)
                for el in root.iter():
                    tag=el.tag.rsplit('}',1)[-1].lower(); val=(el.text or '').strip()
                    if not val:continue
                    if tag=='title' and not title:title=val
                    elif tag in ('artist','creator') and not artist:artist=val
                    elif tag=='album' and not album:album=val
                    elif tag in ('albumarturi','albumarturl') and not art:art=val
            except Exception:
                pass
        if not title and uri:
            try:title=urllib.parse.unquote(uri.rsplit('/',1)[-1]).rsplit('.',1)[0]
            except Exception:title='Lecture externe'
        return {'active':True,'external':True,'index':0,'count':1,'title':title or 'Lecture externe','artist':artist,'album':album,'album_id':'','art':art,'pos':_hms_seconds(rel),'duration':_hms_seconds(dur),'transport':st,'mode':'normal','next_ready':False,'renderer_name':STATE.get('renderer_name','Aucun Renderer sélectionné'),'renderer_uri':uri}
    except Exception as e:
        print('[Renderer] état externe illisible:',repr(e));return None

def _norm_renderer_uri(uri):
    try:return urllib.parse.unquote(str(uri or '')).strip()
    except:return str(uri or '').strip()

def renderer_taken_over(ext=None):
    """Détecte une vraie prise de contrôle externe sans tuer le moniteur sur une simple réécriture d'URI.

    APK_031 : plusieurs renderers / MediaServers republient TrackURI sous une forme différente
    (URL normalisée, redirection, encodage différent). Une différence d'URI seule n'est donc plus
    considérée comme une prise de contrôle. Il faut aussi que les métadonnées identifient clairement
    une autre piste que celle que MP3F croit lire.
    """
    expected=_norm_renderer_uri(STATE.get('expected_renderer_uri',''))
    if not expected:return False
    if ext is None:ext=external_renderer_snapshot()
    if not ext:return False
    actual=_norm_renderer_uri(ext.get('renderer_uri',''))
    if not actual or actual==expected:return False

    try:
        idx=int(STATE.get('normal_index',0) or 0)
        item=STATE.get('items',[{}])[idx]
    except Exception:
        item={}

    def norm_text(v):
        return re.sub(r'\s+',' ',str(v or '').strip()).casefold()

    ext_title=norm_text(ext.get('title'))
    cur_title=norm_text(item.get('title'))
    ext_album=norm_text(ext.get('album'))
    cur_album=norm_text(item.get('album') or STATE.get('album_title'))

    # Métadonnées absentes ou même piste : ne jamais tuer le moniteur.
    if not ext_title or not cur_title:return False
    if ext_title==cur_title and (not ext_album or not cur_album or ext_album==cur_album):
        return False

    # Ici seulement, les métadonnées indiquent réellement une autre piste.
    return True

def relinquish_local_playback():
    """Abandonne notre contexte local sans envoyer STOP au renderer."""
    if STATE.get('external_takeover'):return
    STATE['external_takeover']=True
    STATE['stopped']=True
    STATE['normal_generation']+=1
    sess=STATE.get('session')
    if sess:
        try:sess.cancel()
        except Exception:pass
    print('[Renderer] prise de contrôle externe détectée — synchronisation de la lecture distante')


def _rel_time(seconds):
    seconds=max(0,int(round(float(seconds))))
    h=seconds//3600; m=(seconds%3600)//60; s=seconds%60
    return f"{h:02d}:{m:02d}:{s:02d}"

def seek_current(local_seconds):
    """Déplace la lecture dans la piste logique actuellement affichée.

    Normal  : REL_TIME correspond directement à la piste.
    Gapless : le renderer lit un long flux album ; on convertit donc le temps
              local de la piste en temps absolu dans ce flux.
    """
    if STATE.get("stopped",True) or not STATE.get("items"):
        raise RuntimeError("Aucune lecture en cours")

    gi=current_logical_index()
    meta=STATE["metas"][gi]
    dur=(meta[2]["total"]/meta[2]["sample_rate"]) if meta else duration_for_ui(gi)
    if dur<=0:
        raise RuntimeError("Durée de piste inconnue")

    local_seconds=max(0.0,min(float(local_seconds),max(0.0,dur-0.25)))

    if STATE["mode"]=="normal":
        target=local_seconds
    else:
        sess=STATE.get("session")
        if not sess:
            raise RuntimeError("Session Gapless absente")
        target=local_seconds
        # Le CA1000T voit le flux Gapless comme une seule longue piste.
        for i in range(sess.start_index,gi):
            m=STATE["metas"][i]
            if m is None:
                m=ensure_track_meta(i)
            target+=m[2]["total"]/m[2]["sample_rate"]

    before=transport_state()
    if STATE.get('audio_output')=='android':
        bridge=_android_audio_bridge()
        if not bridge:raise RuntimeError('Lecteur Android indisponible')
        bridge.seek(int(local_seconds*1000))
        return {'index':gi,'local':local_seconds,'renderer':local_seconds,'state':before}
    avsoap("Seek",
           "<InstanceID>0</InstanceID>"
           "<Unit>REL_TIME</Unit>"
           f"<Target>{_rel_time(target)}</Target>")
    print(f"[Seek] piste {gi+1:02d} → {local_seconds:.1f}s "
          f"(renderer {_rel_time(target)}, mode {STATE['mode']})")

    # Seek ne doit pas transformer une pause en lecture.
    # Normalement le renderer conserve l'état ; on ne force rien ici.
    return {"index":gi,"local":local_seconds,"renderer":target,"state":before}



def _android_gapless_keepalive(start: bool):
    """Start/stop Android foreground protection for an active Gapless stream.

    On Linux this is a no-op. On Android the bridge keeps CPU + Wi-Fi awake so
    the Python stitcher and HTTP stream are not suspended when the screen is off.
    """
    try:
        from java import jclass
        bridge=jclass('fr.fredbottaro.ultimateaudio.GaplessKeepAliveBridge')
        if start:
            ok=bool(bridge.start())
            print(f"[Android] protection Gapless {'active' if ok else 'indisponible'}")
            return ok
        bridge.stop()
        print("[Android] protection Gapless libérée")
        return True
    except Exception as e:
        # Expected on desktop/Linux builds where the Java bridge does not exist.
        if platform.system().lower()=='android':
            print('[Android] protection Gapless impossible:',repr(e))
        return False

def stop_ca():
    if STATE.get('audio_engine')=='virtuoso' and STATE.get('audio_output')=='android':
        _usb_engine_class().stopLibraryQueue()
        return
    if STATE.get('audio_output')=='android':
        bridge=_android_audio_bridge()
        if bridge:bridge.stop()
        return
    try:avsoap("Stop","<InstanceID>0</InstanceID>")
    except:pass

def hard_stop():
    _android_gapless_keepalive(False)
    # STOP FredPlayer = arrêter le renderer ET invalider l'ancien contexte de lecture.
    # Ainsi un Play ultérieur ne peut pas ressusciter l'ancienne URI.
    stop_ca()
    if STATE.get('audio_output')=='android':_forget_remote_usb()
    sess=STATE.get("session")
    if sess:
        try:sess.cancel()
        except:pass
    STATE["session"]=None
    STATE["generation"]+=1
    STATE["normal_generation"]+=1
    STATE["last_logical_index"]=None
    STATE["selected_index"]=None
    STATE["stopped"]=True
    _purge_smb_stream_cache()
    print("[STOP] contexte de lecture purgé ; cache SMB de lecture vidé")

def _vq_remote_state():
    """Read the renderer-owned queue; never infer its current track from our stale index."""
    host=STATE.get('vq_active_host')
    if not host or STATE.get('audio_output')=='android':return None
    try:
        creds=_vq_credentials()
        token=creds.get('tokens',{}).get(host,'')
        if not token:return None
        return _vq_request('http://'+host+':9200/virtuoso/queue/v1/command',
            {'action':'queue.state'},
            {'X-Virtuoso-Device':creds['device_id'],'X-Virtuoso-Token':token},timeout=1.5)
    except Exception as e:
        print('[Virtuoso Queue v1] état renderer indisponible:',repr(e))
        return None

def _vq_remote_command(action):
    host=STATE.get('vq_active_host')
    if not host:return False
    creds=_vq_credentials();token=creds.get('tokens',{}).get(host,'')
    if not token:return False
    _vq_request('http://'+host+':9200/virtuoso/queue/v1/command',
        {'action':action},
        {'X-Virtuoso-Device':creds['device_id'],'X-Virtuoso-Token':token},timeout=4)
    return True

def _vq_controller_snapshot():
    q=_vq_remote_state()
    if not q:return None
    tracks=q.get('tracks') or []
    idx=q.get('index',-1)
    if not isinstance(idx,int) or not 0<=idx<len(tracks):return None
    tr=tracks[idx];transport=q.get('transport','STOPPED')
    return {'active':transport in ('PLAYING','PAUSED_PLAYBACK','TRANSITIONING'),
        'index':idx,'count':len(tracks),'title':tr.get('title') or 'Piste réseau',
        'artist':tr.get('artist',''),'album':tr.get('album',''),
        'art':tr.get('art',''),'album_id':STATE.get('album_id',''),
        'pos':float(q.get('position_ms') or 0)/1000,
        'duration':float(q.get('duration_ms') or 0)/1000,
        'transport':transport,'mode':'normal','next_ready':idx+1<len(tracks),
        'renderer_name':STATE.get('renderer_name','Virtuoso'),
        'external_renderer':True,'audio_output':'renderer'}

def playpause_ca():
    if STATE.get('audio_engine')=='virtuoso' and STATE.get('audio_output')=='android':
        native=_usb_engine_class();status=_usb_engine_status()
        if status.get('running'):
            r=json.loads(str(native.pauseResumeLibraryQueue()))
            if not r.get('ok'):raise RuntimeError(r.get('error','Pause USB impossible'))
        elif STATE.get('items'):
            if STATE.get('mode')=='gapless':start_track(int(STATE.get('selected_index') or 0))
            else:_start_usb_library(int(STATE.get('selected_index') or 0))
        return
    # V0.812: the renderer owns the queue. Never treat the controller's
    # outdated STOPPED/index=0 state as permission to restart track one.
    if STATE.get('vq_active_host') and STATE.get('audio_output')!='android':
        q=_vq_remote_state()
        if q is None:
            raise RuntimeError('Renderer Virtuoso injoignable : lecture non modifiée')
        action='transport.pause' if q.get('transport')=='PLAYING' else 'transport.play'
        _vq_remote_command(action)
        return
    if STATE.get('audio_output')=='android' and not STATE.get('stopped'):
        bridge=_android_audio_bridge()
        if bridge:bridge.pauseResume()
        return
    # Si rien n'a encore été sélectionné dans l'album courant, Play signifie
    # naturellement « lire l'album depuis le début ».
    if STATE.get("stopped",False):
        if not STATE.get("items"):
            return
        idx=STATE.get("selected_index")
        if idx is None:
            idx=0
        if STATE.get("mode")=="gapless":
            start_gapless(idx,False)
        else:
            start_normal(idx)
        return
    if transport_state()=="PLAYING":
        avsoap("Pause","<InstanceID>0</InstanceID>")
    else:
        avsoap("Play","<InstanceID>0</InstanceID><Speed>1</Speed>")

def local_ip_for(target):
    s=socket.socket(socket.AF_INET,socket.SOCK_DGRAM)
    try:s.connect((target,5500)); return s.getsockname()[0]
    finally:s.close()

def _renderer_art_url(art):
    """Return an artwork URI an external renderer can actually fetch.

    Local and SMB catalogues keep extracted covers in MP3F's private storage
    and expose them to the UI as /local-art/<key>.  UPnP renderers cannot
    resolve such a relative URI, so we always publish it through MP3F's HTTP
    server.  Absolute HTTP(S) artwork supplied by a MediaServer is preserved.
    """
    art=str(art or '').strip()
    if not art:
        return ''
    if art.startswith(('http://','https://')):
        return art
    # Be defensive: a catalogue/bridge may occasionally hand us a private
    # filesystem path instead of the already registered /local-art/... URI.
    try:
        ap=Path(art)
        if ap.is_absolute() and ap.is_file():
            art=_local_art_url(str(ap))
    except Exception:
        pass
    if art.startswith('/'):
        try:
            target=STATE.get('renderer_ip') or STATE.get('source_ip') or '127.0.0.1'
            host=local_ip_for(target)
            port=int(STATE.get('port') or FREDPLAYER_PORT)
            absolute=f"http://{host}:{port}{art}"
            print('[Pochette→Renderer]',absolute)
            return absolute
        except Exception as e:
            print('[Pochette] URL réseau impossible:',repr(e))
    return art

def item_didl(item,url=None,duration=None,album_mode=False):
    u=url or item["url"]; title=(STATE["album_title"] if album_mode else item["title"]) or "FredPlayer"
    artist=(STATE["album_artist"] if album_mode else (item["artist"] or item["albumartist"]))
    album=STATE["album_title"] or item["album"]
    # Normal playback must describe the item actually sent to the renderer.
    # This matters after a source switch (UPnP <-> local <-> SMB): a stale
    # album_art in STATE must never mask the current track's cover.
    art_src=(STATE.get("album_art") or item.get("art") or '') if album_mode else (item.get("art") or STATE.get("album_art") or '')
    art=_renderer_art_url(art_src); durattr=""
    if duration is not None:
        sec=int(round(duration)); h=sec//3600; m=(sec%3600)//60; s=sec%60
        durattr=f' duration="{h:02d}:{m:02d}:{s:02d}"'
    return ('<DIDL-Lite xmlns="urn:schemas-upnp-org:metadata-1-0/DIDL-Lite/" '
      'xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:upnp="urn:schemas-upnp-org:metadata-1-0/upnp/">'
      '<item id="0" parentID="0" restricted="0"><upnp:class>object.item.audioItem.musicTrack</upnp:class>'
      f'<dc:title>{html.escape(title)}</dc:title><upnp:artist>{html.escape(artist or "")}</upnp:artist>'
      f'<upnp:album>{html.escape(album or "")}</upnp:album>'+
      (f'<upnp:albumArtURI>{html.escape(art)}</upnp:albumArtURI>' if art else '')+
      f'<res{durattr} protocolInfo="http-get:*:{html.escape(_mime_for_item(item))}:*">{html.escape(u)}</res></item></DIDL-Lite>')

# Virtuoso Queue Protocol v1 — optional; UPnP remains the fallback.
VQ_DEVICE_FILE=Path.home()/'.fredplayer'/'virtuoso_controller_v1.json'
VQ_CLIENT_LOCK=threading.RLock()

def _vq_credentials():
    with VQ_CLIENT_LOCK:
        try:return json.loads(VQ_DEVICE_FILE.read_text())
        except (OSError,ValueError):
            import secrets
            data={'device_id':secrets.token_hex(16),'tokens':{}}
            VQ_DEVICE_FILE.parent.mkdir(parents=True,exist_ok=True)
            VQ_DEVICE_FILE.write_text(json.dumps(data))
            return data

def _vq_save_credentials(data):
    with VQ_CLIENT_LOCK:
        VQ_DEVICE_FILE.parent.mkdir(parents=True,exist_ok=True)
        tmp=VQ_DEVICE_FILE.with_suffix('.tmp')
        tmp.write_text(json.dumps(data))
        tmp.replace(VQ_DEVICE_FILE)

def _vq_request(url, payload=None, headers=None, timeout=3):
    raw=None if payload is None else json.dumps(payload).encode('utf-8')
    req=urllib.request.Request(url,data=raw,headers={'Content-Type':'application/json',**(headers or {})})
    with urllib.request.urlopen(req,timeout=timeout) as resp:return json.loads(resp.read(2200000))

def _vq_try_queue(index):
    """Send a full remotely accessible HTTP playlist to a compatible Virtuoso renderer.

    Pairing requires physical confirmation on the renderer. No automatic
    pairing to generic UPnP renderers. Network playback stays functional if
    the peer does not implement v1.
    """
    import socket
    if STATE.get('audio_output')=='android':return False
    # Only remote HTTP tracks; Android content:// and SMB tracks require
    # their own local-stream preparation and are not yet queue-transferable.
    items=STATE.get('items') or []
    if not items or not 0<=index<len(items) or len(items)>10000:return False
    tracks=[]
    for it in items:
        uri=str(it.get('url') or '')
        if not uri.startswith(('http://','https://')):return False
        tracks.append({'uri':uri,'title':str(it.get('title') or ''),
                       'artist':str(it.get('artist') or it.get('albumartist') or ''),
                       'album':str(it.get('album') or ''),
                       'art':str(it.get('art') or ''),'metadata':'',
                       'duration':str(item_duration_for_ui(it) or 0)})
    host=STATE.get('renderer_ip') or ''
    if not host or 'virtuoso' not in str(STATE.get('renderer_name') or '').lower():return False
    base='http://'+host+':9200/virtuoso/queue/v1/'
    try:
        cap=_vq_request(base+'capabilities')
        if cap.get('protocol')!=1 or cap.get('queue') is not True:return False
    except Exception:return False
    creds=_vq_credentials(); did=creds['device_id']
    token=creds.get('tokens',{}).get(host)
    def command(tok):
        return _vq_request(base+'command',{'action':'queue.replace','tracks':tracks,'index':index},
                           {'X-Virtuoso-Device':did,'X-Virtuoso-Token':tok},timeout=12)
    try:
        if token:
            try:command(token);return True
            except urllib.error.HTTPError as e:
                if e.code!=403:raise
        # Physical consent is displayed on the renderer, not the controller.
        reply=_vq_request(base+'pair',{'device_id':did,'name':'Virtuoso '+socket.gethostname()},timeout=70)
        token=reply['token']
        command(token)
        creds.setdefault('tokens',{})[host]=token
        _vq_save_credentials(creds)
        return True
    except Exception as e:
        print('[Virtuoso Queue v1] association/transfert échoué :',repr(e))
        return False

def set_uri_play(url,didl):
    STATE['vq_active_host']=None
    avsoap("SetAVTransportURI","<InstanceID>0</InstanceID>"+f"<CurrentURI>{html.escape(url)}</CurrentURI>"+
           f"<CurrentURIMetaData>{html.escape(didl,quote=False)}</CurrentURIMetaData>")
    STATE["expected_renderer_uri"]=str(url or '')
    STATE["external_takeover"]=False
    avsoap("Play","<InstanceID>0</InstanceID><Speed>1</Speed>")

# NORMAL
def start_normal(index):
    if STATE.get('audio_engine')=='virtuoso' and STATE.get('audio_output')=='android':
        return _start_usb_library(index)
    _android_gapless_keepalive(False)
    if STATE.get('audio_output')=='android':return _android_start_normal(index)
    if not (0<=index<len(STATE["items"])):return
    it=STATE["items"][index]
    raw_url=str(it.get("url") or "")
    is_smb=raw_url.lower().startswith("smb://")
    prepared_url=None

    # APK_043 — priorité au clic utilisateur.
    # Pour SMB, préparer d'abord la piste demandée AVANT d'arrêter la lecture
    # actuelle. Ainsi une copie réseau lente ne produit plus 30–45 s de silence.
    # Le pont Java demande au scanner de céder temporairement l'I/O, puis le scan
    # reprend automatiquement.
    if is_smb:
        prepared_url=_local_item_stream_url(it,playback_priority=True)

    sess=STATE.get("session")
    if sess:sess.cancel()
    STATE["generation"]+=1; STATE["normal_generation"]+=1; gen=STATE["normal_generation"]
    STATE["normal_index"]=index; STATE["selected_index"]=index
    STATE["mode"]="normal"; STATE["last_logical_index"]=index
    STATE["stopped"]=False
    STATE['vq_active_host']=None
    # A Virtuoso renderer can own the queue and advance without the phone.
    # Do not launch the phone-side auto-next monitor in that case.
    if not is_smb and _vq_try_queue(index):
        STATE['vq_active_host']=STATE.get('renderer_ip')
        STATE['expected_renderer_uri']=raw_url
        STATE['external_takeover']=False
        print(f'[Virtuoso Queue v1] file transférée ({len(STATE["items"])} pistes), départ {index+1}')
        return
    stop_ca(); time.sleep(.20)
    if raw_url.startswith(("content://","smb://")):
        url=prepared_url or _local_item_stream_url(it)
        set_uri_play(url,item_didl(it,url=url,duration=duration_for_ui(index)))
        print(f"[Local→Renderer] piste {index+1:02d} : {it['title']} — {url}")
        if is_smb:
            # Keep previous/current/N+1/N+2. The next tracks are copied while the
            # current track is already playing, so jCIFS is never on the timing-critical edge.
            _purge_smb_stream_cache(range(max(0,index-1),min(len(STATE['items']),index+3)))
            _start_smb_prefetch(index,gen)
    else:
        ensure_track_meta(index)
        set_uri_play(it["url"],item_didl(it))
        print(f"[Normal] piste {index+1:02d} : {it['title']}")
    threading.Thread(target=normal_monitor,args=(gen,index),daemon=True).start()

def _same_logical_track(ext,item):
    """Tolère une URI réécrite/normalisée par le renderer si les métadonnées
    correspondent clairement à la piste que MP3F vient de lancer.

    Certains renderers republient TrackURI sous une forme légèrement différente
    de l'URI fournie à SetAVTransportURI. Une comparaison d'URI stricte pouvait
    alors être prise à tort pour une prise de contrôle externe et tuer le
    moniteur chargé d'enchaîner N+1.
    """
    if not ext or not item:
        return False
    def norm_text(v):
        return re.sub(r'\s+',' ',str(v or '').strip()).casefold()
    et=norm_text(ext.get('title')); it=norm_text(item.get('title'))
    if not et or not it or et!=it:
        return False
    ea=norm_text(ext.get('album')); ia=norm_text(item.get('album'))
    if ea and ia and ea!=ia:
        return False
    return True

def normal_monitor(gen,index):
    """Surveille une lecture Normal et enchaîne N+1 sans rogner la fin de N.

    APK_031 :
      * la position ne déclenche plus jamais à elle seule le passage à N+1 ;
      * à partir de la dernière seconde théorique, on resserre le polling ;
      * N+1 part dès que le renderer annonce réellement STOPPED/NO_MEDIA_PRESENT ;
      * une URI simplement normalisée par le renderer n'est plus confondue avec
        une prise de contrôle externe si titre/album correspondent à la piste.
    """
    it=STATE["items"][index]
    dur=duration_for_ui(index)
    if dur<=0 and not str(it.get("url") or "").startswith(("content://","smb://")):
        try:
            meta=ensure_track_meta(index)
            dur=meta[2]["total"]/meta[2]["sample_rate"]
        except Exception as e:
            print(f"[Normal monitor] durée distante inconnue piste {index+1:02d}: {e!r}")
            dur=0.0

    saw=False
    last_pos=0.0
    near_end=False
    while STATE["running"] and gen==STATE["normal_generation"] and STATE["mode"]=="normal":
        ext=external_renderer_snapshot()
        if renderer_taken_over(ext):
            if _same_logical_track(ext,it):
                # Le renderer a seulement réécrit/normalisé l'URI. Adoptons sa
                # forme réelle pour les comparaisons suivantes et continuons.
                actual=str((ext or {}).get('renderer_uri') or '')
                if actual:
                    STATE['expected_renderer_uri']=actual
                    print(f"[Renderer] URI normalisée acceptée pour piste {index+1:02d}")
            else:
                relinquish_local_playback();return

        if ext:
            st=(ext.get('transport') or '').upper()
            pos=float(ext.get('pos') or 0.0)
        else:
            st=(transport_state() or '').upper()
            # Quand le renderer est STOPPED, GetPositionInfo peut revenir à 0.
            # On ne dépend donc pas de la position pour reconnaître la fin.
            pos=position_seconds() if st in ('PLAYING','PAUSED_PLAYBACK','TRANSITIONING') else last_pos

        if pos>0:
            last_pos=pos
        if st=='PLAYING':
            saw=True

        # La durée sert seulement à armer un polling plus rapide. Elle ne doit
        # JAMAIS provoquer une coupure anticipée de la piste courante.
        if saw and dur>0 and last_pos>=max(0.0,dur-1.0):
            near_end=True

        if saw and st in ('STOPPED','NO_MEDIA_PRESENT'):
            print(f"[Normal monitor] fin réelle piste {index+1:02d} détectée ({st}) — enchaînement N+1")
            if index+1<len(STATE["items"]):
                start_normal(index+1)
            return

        # 100 ms dans la dernière seconde : le délai ajouté par MP3F après le
        # STOP reste très inférieur à 1 s sur un renderer/réseau réactif.
        time.sleep(.10 if near_end else .35)

# GAPLESS
class Cancelled(Exception):pass
class Session:
    def __init__(self,generation,start_index,path):
        self.generation=generation; self.start_index=start_index; self.path=path; self.written=0
        self.done=False; self.error=None; self.cancelled=False; self.cv=threading.Condition(); self.play_started=False
        self.stitch_track_index=start_index; self.stitch_added_seconds=0.0; self.stitch_total_seconds=0.0
    def update(self,n):
        with self.cv:self.written=n; self.cv.notify_all()
    def finish(self,error=None):
        with self.cv:self.done=True; self.error=error; self.cv.notify_all()
    def cancel(self):
        with self.cv:self.cancelled=True; self.done=True; self.cv.notify_all()

def new_gapless_tmp_path(generation):
    """Return an Android-safe temporary path and discard the previous stitch."""
    GAPLESS_TMP_ROOT.mkdir(parents=True,exist_ok=True)
    for old in GAPLESS_TMP_ROOT.glob("fredplayer_integrated_*.flac"):
        try:old.unlink()
        except OSError:pass
    return GAPLESS_TMP_ROOT/f"fredplayer_integrated_{generation}.flac"

def check_session(sess):
    if sess.cancelled or sess.generation!=STATE["generation"]:raise Cancelled()

def cache_path(index):return STATE["cache_dir"]/f"{index:03d}.flac"

def analyze_cached(index):
    p=cache_path(index)
    if not p.exists():return None
    with STATE["plan_lock"]:plan=STATE["plan_cache"].get(index)
    if plan is not None:return plan
    t0=time.perf_counter(); plan=stitch.analyze([str(p)])
    with STATE["plan_lock"]:STATE["plan_cache"][index]=plan
    print(f"[Indexation] piste {index+1:02d} analysée en {time.perf_counter()-t0:.2f}s")
    return plan

def next_ready(index=None):
    if STATE["mode"]!="gapless":return True
    if index is None:index=current_logical_index()
    ni=index+1
    if ni>=len(STATE["items"]):return False
    return cache_path(ni).exists() and STATE["plan_cache"].get(ni) is not None

def _copy_local_item_to_gapless_cache(index,final,part,sess=None):
    """Copy a SAF-authorised FLAC into Stitch's existing album cache."""
    item=STATE["items"][index]
    uri=str(item.get("uri") or item.get("url") or "")
    if not uri.startswith("content://"):
        raise RuntimeError("Gapless local : URI SAF absente")
    bridge=_android_local_bridge()
    if bridge is None:
        raise RuntimeError("Gapless local : pont SAF indisponible")
    name=str(item.get("file_name") or item.get("title") or f"track-{index+1}.flac")
    if not name.lower().endswith(".flac"):name+=".flac"
    src=Path(str(bridge.materializeContentUri(uri,name)))
    if sess is not None:check_session(sess)
    if not src.is_file() or src.stat().st_size<=0:
        raise RuntimeError(f"Gapless local : piste {index+1} illisible")
    if src.resolve()!=final.resolve():
        shutil.copyfile(src,part)
        if sess is not None:check_session(sess)
        part.replace(final)
    print(f"[Gapless SAF] piste {index+1:02d} prête dans le cache")
    return final

def _copy_smb_item_to_gapless_cache(index,final,part,sess=None):
    item=STATE["items"][index]
    bridge=_android_smb_bridge()
    if bridge is None: raise RuntimeError("Pont SMB Android indisponible")
    name=str(item.get("file_name") or item.get("title") or f"track-{index+1}.flac")
    t0=time.perf_counter()
    src=Path(str(bridge.materializeSmbUrl(str(item.get("url") or ""),name)))
    if sess is not None: check_session(sess)
    shutil.copyfile(src,part)
    if sess is not None: check_session(sess)
    part.replace(final)
    print(f"[Gapless SMB] piste {index+1:02d} mise en cache en {time.perf_counter()-t0:.2f}s")
    return final

def _download_to_cache(index):
    item=STATE["items"][index]; final=cache_path(index); part=final.with_suffix(".part")
    ev=STATE["cache_events"].setdefault(index,threading.Event())
    if final.exists():
        analyze_cached(index); ev.set(); return
    t0=time.perf_counter(); total=0
    try:
        if str(item.get("uri") or item.get("url") or "").startswith("content://"):
            _copy_local_item_to_gapless_cache(index,final,part)
            total=final.stat().st_size if final.exists() else 0
        elif str(item.get("url") or "").lower().startswith("smb://"):
            _copy_smb_item_to_gapless_cache(index,final,part)
            total=final.stat().st_size if final.exists() else 0
        else:
            req=urllib.request.Request(item["url"],headers={"User-Agent":f"FredPlayer-Integrated-Lab/{VERSION}"})
            with urllib.request.urlopen(req,timeout=120) as r,part.open("wb") as f:
                while True:
                    b=r.read(256*1024)
                    if not b:break
                    f.write(b); total+=len(b)
            part.replace(final)
        print(f"[Préchargement] piste {index+1:02d} téléchargée : {total/1024/1024:.1f} MiB en {time.perf_counter()-t0:.2f}s")
        analyze_cached(index); print(f"[Préchargement] piste {index+1:02d} prête (fichier + indexation)")
    except Exception as e:
        print(f"[Préchargement] erreur piste {index+1:02d} :",e)
        try:part.unlink()
        except:pass
    finally:ev.set()

def prefetch(index):
    if index<0 or index>=len(STATE["items"]):return
    final=cache_path(index)
    with STATE["cache_lock"]:
        if final.exists():
            if STATE["plan_cache"].get(index) is None:
                print(f"[Cache gapless] réutilisation piste {index+1:02d}")
                threading.Thread(target=analyze_cached,args=(index,),daemon=True).start()
            return
        ev=STATE["cache_events"].get(index)
        if ev and not ev.is_set():return
        STATE["cache_events"][index]=threading.Event()
        threading.Thread(target=_download_to_cache,args=(index,),daemon=True).start()

def warm_gapless_cache_from(index):
    """Continue filling the persistent Gapless cache even if the user chooses
    immediate normal playback. This worker is deliberately independent from
    the stitched playback Session.
    """
    if not STATE.get('items') or STATE.get('cache_dir') is None:return
    if STATE.get('gapless_cache_warming'):return
    STATE['gapless_cache_warming']=True
    STATE['gapless_cache_ready']=False
    try:
        for i in range(max(0,index),len(STATE['items'])):
            final=cache_path(i)
            if final.exists():
                try:analyze_cached(i)
                except Exception:pass
                continue
            prefetch(i)
            ev=STATE['cache_events'].get(i)
            if ev:
                while not ev.wait(.25):
                    if not STATE.get('running'):return
        ready=True
        for i in range(max(0,index),len(STATE['items'])):
            if not cache_path(i).exists():ready=False;break
        STATE['gapless_cache_ready']=ready
        if ready and STATE.get('gapless_prepare_state') in ('background','needed'):
            STATE['gapless_prepare_state']='ready'
    finally:
        STATE['gapless_cache_warming']=False

def get_cached_or_download(index,sess):
    final=cache_path(index)
    if final.exists():
        print(f"[Cache gapless] HIT piste {index+1:02d}")
        return final
    ev=STATE["cache_events"].get(index)
    if ev and not ev.is_set():
        print(f"[Cache] piste {index+1:02d} en préparation — attente...")
        while not ev.wait(.25):check_session(sess)
        if final.exists():return final
    item=STATE["items"][index]; part=final.with_suffix(".part"); total=0; t0=time.perf_counter()
    if str(item.get("uri") or item.get("url") or "").startswith("content://"):
        _copy_local_item_to_gapless_cache(index,final,part,sess)
        total=final.stat().st_size if final.exists() else 0
    elif str(item.get("url") or "").lower().startswith("smb://"):
        _copy_smb_item_to_gapless_cache(index,final,part,sess)
        total=final.stat().st_size if final.exists() else 0
    else:
        req=urllib.request.Request(item["url"],headers={"User-Agent":f"FredPlayer-Integrated-Lab/{VERSION}"})
        with urllib.request.urlopen(req,timeout=120) as r,part.open("wb") as f:
            while True:
                check_session(sess); b=r.read(256*1024)
                if not b:break
                f.write(b); total+=len(b)
        part.replace(final)
    print(f"[Remote] piste {index+1:02d}: {total/1024/1024:.1f} MiB en {time.perf_counter()-t0:.2f}s")
    return final

def _flac_audio_offset(buf):
    """Return the byte offset of the first FLAC audio frame once the complete
    metadata chain is present in *buf*.  None means: need more bytes.

    We intentionally parse only the FLAC container header here.  For the first
    track of a stitched stream the frame/sample numbering already starts at 0,
    so those frames can be relayed verbatim while the original file is still
    arriving from a slow MediaServer.
    """
    # A few encoders put a small ID3 block before the native FLAC marker.
    marker=buf.find(b"fLaC",0,min(len(buf),1024*1024))
    if marker<0:
        return None
    pos=marker+4
    while True:
        if len(buf)<pos+4:return None
        h=buf[pos]
        n=(buf[pos+1]<<16)|(buf[pos+2]<<8)|buf[pos+3]
        end=pos+4+n
        if len(buf)<end:return None
        last=bool(h&0x80)
        pos=end
        if last:return pos

def _stream_first_remote(index,sess,out):
    """Download the first uncached track once, cache it, and simultaneously
    feed its FLAC frames to the stitched session.  This is the real prebuffer:
    playback can begin after ~initial_buffer_mib instead of after the complete
    first file has been downloaded.
    """
    item=STATE["items"][index]; final=cache_path(index); part=final.with_suffix(".part")
    t0=time.perf_counter(); total=0; audio_off=None; pending=bytearray(); emitted=0; first_audio_t=None
    req=urllib.request.Request(item["url"],headers={"User-Agent":f"FredPlayer-Integrated-Lab/{VERSION}"})
    try:
        with urllib.request.urlopen(req,timeout=120) as r,part.open("wb") as f:
            while True:
                check_session(sess)
                b=r.read(256*1024)
                if not b:break
                f.write(b); total+=len(b)
                if audio_off is None:
                    pending.extend(b)
                    audio_off=_flac_audio_offset(pending)
                    if audio_off is None:
                        # A FLAC metadata area this large would be pathological;
                        # abort the fast path rather than accumulating forever.
                        if len(pending)>16*1024*1024:
                            raise RuntimeError("en-tête FLAC trop volumineux pour le prébuffer")
                        continue
                    chunk=bytes(pending[audio_off:]); pending.clear()
                    if chunk:
                        out.write(chunk); emitted+=len(chunk); first_audio_t=time.perf_counter()
                else:
                    out.write(b); emitted+=len(b)
                if out.tell()-sess.written>=512*1024:
                    out.flush(); sess.update(out.tell())
        part.replace(final)
        out.flush(); sess.update(out.tell())
        elapsed=time.perf_counter()-t0
        fa=(first_audio_t-t0) if first_audio_t is not None else elapsed
        print(f"[Remote stream] piste {index+1:02d}: {total/1024/1024:.1f} MiB en {elapsed:.2f}s — premiers frames en {fa:.2f}s")
        return final
    except Exception:
        try:part.unlink()
        except:pass
        raise

def builder(sess,meta):
    items=STATE["items"]; metas=STATE["metas"]; sr=STATE["sample_rate"]; cumulative=0
    sess.stitch_total_seconds=sum(metas[i][2]["total"] for i in range(sess.start_index,len(items)))/sr
    try:
        with sess.path.open("wb") as out:
            out.write(meta); out.flush(); sess.update(out.tell())
            for gi in range(sess.start_index,len(items)):
                check_session(sess)
                sess.stitch_track_index=gi
                if gi>sess.start_index and sess.play_started:
                    # 0.956: Android MediaPlayer reads the growing FLAC over HTTP
                    # loopback. Never defer the next track based on playback time:
                    # a stalled or premature STOPPED state can keep position at
                    # zero and leave the stitch builder waiting indefinitely.
                    # Build subsequent tracks eagerly; the receiver remains the
                    # same single FLAC stream, without a MediaPlayer restart.
                    if STATE.get('audio_output')=='android':
                        print(f"[Gapless Android] couture anticipée piste {gi+1:02d}")
                    else:
                        while True:
                            check_session(sess); ahead=max(0,cumulative/sr-position_seconds())
                            if ahead<=STATE["resume_ahead"]:break
                            print(f"[Buffer] {ahead:.0f}s d'avance — réseau au repos",end="\r",flush=True); time.sleep(1)
                        print(f"\n[Buffer] Reprise réseau : avance ≈ {ahead:.0f}s")
                # First uncached track: stream its native FLAC frames while the
                # file is still being downloaded.  Because this is the first
                # logical track, its sample numbers already start at zero and do
                # not need rewriting.  This turns the advertised 8 MiB buffer
                # into a *real* 8 MiB startup buffer on slow sources such as the
                # CA1000T.
                if (gi==sess.start_index and not cache_path(gi).exists()
                    and str(items[gi].get("url") or "").lower().startswith(("http://","https://"))):
                    _stream_first_remote(gi,sess,out)
                    cumulative+=metas[gi][2]["total"]; sess.stitch_added_seconds=cumulative/sr; out.flush(); sess.update(out.tell())
                    print(f"[Stitch streaming] piste {gi+1:02d} ajoutée — {cumulative/sr:.1f}s construits")
                    continue
                p=get_cached_or_download(gi,sess); check_session(sess)
                plan=analyze_cached(gi)
                if plan is None:
                    plan=stitch.analyze([str(p)])
                    with STATE["plan_lock"]:STATE["plan_cache"][gi]=plan
                src=plan["sources"][0]; raw=src["raw"]
                for pos,size,h,bs,newnum,out_size in src["frames"]:
                    check_session(sess); out.write(stitch.rewrite_frame(raw[pos:pos+size],h,cumulative+newnum))
                    if out.tell()-sess.written>=512*1024:out.flush(); sess.update(out.tell())
                cumulative+=metas[gi][2]["total"]; sess.stitch_added_seconds=cumulative/sr; out.flush(); sess.update(out.tell())
                print(f"[Stitch] piste {gi+1:02d} ajoutée — {cumulative/sr:.1f}s construits")
        sess.finish(); print("[Stitch] Session entièrement construite.")
    except Cancelled:
        print("[Session] ancien flux annulé."); sess.finish()
    except Exception as e:
        print("[ERREUR builder]",repr(e)); sess.finish(e)

def gapless_keepalive_monitor(generation,total_duration):
    """Release Android keep-alive when the Gapless album ends naturally."""
    saw_playing=False
    while STATE.get("running") and generation==STATE.get("generation") and STATE.get("mode")=="gapless":
        try:
            st=transport_state()
            pos=position_seconds()
            if st=="PLAYING":
                saw_playing=True
            if saw_playing and (st in ("STOPPED","NO_MEDIA_PRESENT") or pos>=max(0.0,total_duration-0.6)):
                print("[Android] fin Gapless — protection arrière-plan libérée")
                _android_gapless_keepalive(False)
                return
        except Exception as e:
            print("[Android] monitor Gapless:",repr(e))
        time.sleep(.75)

def start_gapless(index,is_navigation=False):
    _android_gapless_keepalive(True)
    prep_token=STATE.get('gapless_prepare_token',0)
    STATE['gapless_prepare_state']='preparing'
    STATE['gapless_prepare_started']=time.time()
    STATE['gapless_prepare_index']=index
    STATE['gapless_prepare_error']=''
    # Ne pas lancer ici le remplissage intégral du cache en parallèle de la
    # préparation initiale. Sur un serveur lent comme le CA1000T, le téléchargement
    # massif de la piste 2 saturait le lien pendant l'analyse des métadonnées et
    # repoussait le Play. Le builder Gapless remplit déjà le cache séquentiellement ;
    # le préchargement roulant prendra le relais après le démarrage.
    try:
      with STATE["nav_lock"]:
        STATE["selected_index"]=index
        old=STATE.get("session")
        if old:old.cancel()
        STATE["normal_generation"]+=1; STATE["last_logical_index"]=None
        STATE["generation"]+=1; gen=STATE["generation"]; stop_ca()
        STATE["stopped"]=False
        items=STATE["items"]
        t_meta=time.perf_counter()
        ensure_gapless_meta_from(index)
        print(f"[Gapless] métadonnées album vérifiées en {time.perf_counter()-t_meta:.2f}s")
        if prep_token!=STATE.get('gapless_prepare_token',0):raise Cancelled()
        metas=STATE["metas"]; sr=STATE["sample_rate"]
        total_samples=sum(metas[i][2]["total"] for i in range(index,len(items)))
        meta=global_metadata(metas[index][0],metas[index][1],total_samples); duration=total_samples/sr
        sess=Session(gen,index,new_gapless_tmp_path(gen)); STATE["session"]=sess; STATE["mode"]="gapless"
        threading.Thread(target=builder,args=(sess,meta),daemon=True).start()
        bm=STATE["nav_buffer_mib"] if is_navigation else STATE["initial_buffer_mib"]
        threshold=int(bm*1024*1024)
        # Optimisation de démarrage :
        # si la première piste fournit au moins ~20 s d'autonomie, inutile
        # d'attendre que la piste suivante soit entièrement téléchargée.
        # On démarre lorsque ~80 % du fichier de départ (max. buffer normal)
        # est construit. Pour une intro très courte, on conserve la politique
        # prudente d'origine.
        if not is_navigation:
            first_dur=metas[index][2]["total"]/sr
            first_size=_num(items[index].get("size"),0)
            if first_dur>=20.0 and first_size>0:
                fast_threshold=max(1024*1024, int(first_size*0.80))
                threshold=min(threshold,fast_threshold)
                bm=threshold/1024/1024
                print(f"[Prébuffer] Démarrage optimisé : {bm:.1f} MiB (piste initiale {first_dur:.1f}s)")
            else:
                print(f"[Prébuffer] Démarrage prudent : {bm:.1f} MiB")
        else:
            print(f"[Prébuffer] Navigation : {bm:.1f} MiB")
        t0=time.perf_counter()
        with sess.cv:
            while sess.written<threshold and not sess.done:sess.cv.wait(.1)
        check_session(sess)
        if prep_token!=STATE.get('gapless_prepare_token',0):raise Cancelled()
        if sess.error:raise RuntimeError(sess.error)
        if (STATE.get('audio_engine')=='virtuoso'
            and STATE.get('audio_output')=='android'):
            # 0.961-4: USB Stitch experiment. The same growing HTTP FLAC
            # now feeds a dedicated blocking native decoder; no complete-album
            # wait and no complete-source copy on the USB Stitch path.
            # The normal USB file queue remains unchanged.
            STATE['gapless_prepare_state']='usb_streaming'
            STATE['usb_stitch_diag_started']=time.monotonic()
            print('[Gapless USB 0.961-4] Flux progressif prêt : lancement du décodeur')
            bridge=_android_audio_bridge()
            if bridge:bridge.stop()
            native=_usb_engine_class()
            if _usb_engine_status().get('running'):
                native.stopLibraryQueue()
                deadline=time.monotonic()+8
                while _usb_engine_status().get('running') and time.monotonic()<deadline:
                    check_session(sess)
                    time.sleep(.05)
                if _usb_engine_status().get('running'):
                    raise RuntimeError('Le DAC termine encore la lecture précédente')
            url=f"http://127.0.0.1:{STATE['port']}/album.flac?g={gen}"
            ctx=_android_audio_bridge_context_0815()
            # The native queue has only ONE physical item; its logical
            # tracks are recovered from Stitch's sample-count metadata.
            result=json.loads(str(native.startLibraryQueue(ctx,json.dumps(
                [{'uri':url,'title':STATE.get('album_title') or 'Virtuoso Stitch',
                  'progressive_stitch':True}],
                ensure_ascii=False),0)))
            if not result.get('ok'):raise RuntimeError(result.get('error') or 'USB Stitch refusé')
            STATE['usb_stitch_start_index']=index
            STATE['normal_index']=index
            STATE['selected_index']=index
            STATE['stopped']=False
            print('[Gapless USB] FLAC progressif envoyé au moteur USB natif (test 0.961-4)')
        elif STATE.get('audio_output')=='android':
            # Le flux cousu reste servi par le serveur HTTP interne de MPF3.
            # Le lecteur Android doit lire sur loopback, sans solliciter le renderer UPnP.
            url=f"http://127.0.0.1:{STATE['port']}/album.flac?g={gen}"
            bridge=_android_audio_bridge()
            if bridge is None:raise RuntimeError('Lecteur Android indisponible')
            bridge.play(url)
        else:
            url=f"http://{local_ip_for(STATE.get('renderer_ip') or STATE.get('source_ip') or STATE['ca_ip'])}:{STATE['port']}/album.flac?g={gen}"
            set_uri_play(url,item_didl(items[index],url,duration,album_mode=True))
        sess.play_started=True
        threading.Thread(target=gapless_keepalive_monitor,args=(gen,duration),name='mp3f-gapless-keepalive',daemon=True).start()
        print(f"[Gapless] piste {index+1} -> fin lancée en {time.perf_counter()-t0:.2f}s (prébuffer {bm:.1f} MiB)")
        STATE['gapless_prepare_state']='ready'
        # Le builder poursuit déjà le remplissage séquentiel ; ne pas lancer
        # un second téléchargement concurrent qui saturerait le CA1000T.
    except Cancelled:
        # A normal-play fallback may deliberately cancel only the stitched session.
        if STATE.get('gapless_cache_warming'):
            STATE['gapless_prepare_state']='background'
        raise
    except Exception as e:
        _android_gapless_keepalive(False)
        STATE['gapless_prepare_state']='error';STATE['gapless_prepare_error']=str(e)
        raise

def current_logical_index():
    if STATE["mode"]=="normal":
        return STATE["normal_index"]
    sess=STATE.get("session")
    if not sess:
        return 0
    pos=position_seconds(); acc=0.0
    for gi in range(sess.start_index,len(STATE["items"])):
        meta=STATE["metas"][gi]
        if meta is None:
            return gi
        dur=meta[2]["total"]/meta[2]["sample_rate"]
        if pos<acc+dur or gi==len(STATE["items"])-1:
            return gi
        acc+=dur
    return sess.start_index

def logical_position():
    gi=current_logical_index()
    meta=STATE["metas"][gi]
    dur=meta[2]["total"]/meta[2]["sample_rate"] if meta else duration_for_ui(gi)
    if STATE["mode"]=="normal":
        return gi,position_seconds(),dur
    sess=STATE.get("session"); pos=position_seconds(); acc=0.0
    if sess:
        for i in range(sess.start_index,gi):
            m=STATE["metas"][i]
            if m:
                acc+=m[2]["total"]/m[2]["sample_rate"]
    return gi,max(0,pos-acc),dur

def rolling_prefetch_monitor():
    while STATE["running"]:
        try:
            if STATE["mode"]=="gapless" and STATE.get("session"):
                gi=current_logical_index()
                if gi!=STATE.get("last_logical_index"):
                    STATE["last_logical_index"]=gi; print(f"[Piste] entrée sur piste {gi+1:02d}"); prefetch(gi+1)
        except Exception as e: print("[Monitor]",e)
        time.sleep(.5)

def start_track(index):
    if STATE.get('audio_engine')=='virtuoso' and STATE.get('audio_output')=='android':
        if not STATE.get('items') or VIEW.get('album_id')!=STATE.get('album_id'):
            activate_view_for_playback()
        if STATE.get('mode')=='normal':
            return _start_usb_library(int(index))
        _forget_remote_usb()
        # 0.958: the same Stitch builder supplies one continuous FLAC to
        # the native USB decoder. Full-file staging is required for this
        # first USB prototype; Android MediaPlayer is never started.
        STATE['selected_index']=int(index)
        STATE['gapless_prepare_token']=STATE.get('gapless_prepare_token',0)+1
        STATE['gapless_prepare_state']='preparing'
        STATE['gapless_prepare_started']=time.time()
        STATE['gapless_prepare_index']=int(index)
        def _start_usb_stitch():
            try:start_gapless(int(index),False)
            except Cancelled:pass
            except Exception as exc:print('[Gapless USB]',repr(exc))
        threading.Thread(target=_start_usb_stitch,daemon=True,name='Virtuoso-USB-Stitch').start()
        return {'preparing':True,'gapless':True,'usb_stitch':True,'index':int(index)}
    # APK_046 : si l'UI pointe vers un élément apparu pendant une synchro mais pas
    # encore publié dans le catalogue actif, répondre proprement au lieu de lancer
    # une préparation fantôme.
    try:index=int(index)
    except Exception: raise RuntimeError('smb_track_not_available')
    if STATE.get('source_type')=='smb' and (index<0 or index>=len(VIEW.get('items') or [])):
        raise RuntimeError('smb_track_not_available')
    if not STATE.get("items") or VIEW.get("album_id")!=STATE.get("album_id"):
        activate_view_for_playback()
    # 0.957 — SAF local FLAC can now enter Stitch through LocalLibraryBridge.
    # Keep unsupported sources on their established normal path. USB Direct
    # remains independent and is handled at the beginning of this function.
    if (STATE.get('audio_output')=='android'
        and STATE.get('source_type') not in ('upnp','smb','local')):
        STATE['mode']='normal'
        start_normal(index)
        return {'preparing':False}

    # APK_043 — un clic SMB ne doit jamais bloquer la requête HTTP pendant la
    # copie du FLAC. Un seul worker prépare la piste ; les clics répétés sur la
    # même piste n'empilent plus dix copies concurrentes.
    if STATE.get('source_type')=='smb' and STATE.get("mode")=="normal" and STATE.get('audio_output')!='android':
        if STATE.get('smb_start_running'):
            return {'preparing':True,'index':STATE.get('smb_start_index'),'already_running':True}
        STATE['smb_start_token']=int(STATE.get('smb_start_token',0))+1
        token=STATE['smb_start_token']
        STATE['smb_start_running']=True;STATE['smb_start_index']=int(index);STATE['smb_start_error']=''
        STATE['selected_index']=int(index)
        def _smb_run():
            try:
                start_normal(int(index))
            except Exception as e:
                STATE['smb_start_error']=repr(e)
                print('[SMB start]',repr(e))
            finally:
                if token==STATE.get('smb_start_token'):
                    STATE['smb_start_running']=False
                    STATE['smb_start_index']=None
        threading.Thread(target=_smb_run,daemon=True,name='MP3F-SMB-start').start()
        return {'preparing':True,'index':int(index)}

    if STATE["mode"]=="normal":
        start_normal(index)
        return {'preparing':False}
    else:
        STATE['selected_index']=index
        try:
            STATE['gapless_start_cached']=bool(STATE.get('cache_dir')) and (STATE['cache_dir']/f"{index:03d}.flac").exists()
        except Exception:
            STATE['gapless_start_cached']=False
        STATE['gapless_prepare_token']=STATE.get('gapless_prepare_token',0)+1
        STATE['gapless_prepare_state']='preparing'
        STATE['gapless_prepare_started']=time.time()
        STATE['gapless_prepare_index']=index
        def _run():
            try:start_gapless(index,False)
            except Cancelled:pass
            except Exception as e:print('[Gapless async]',repr(e))
        threading.Thread(target=_run,daemon=True).start()
        return {'preparing':True,'gapless':True,'index':int(index)}

def listen_now_normal():
    idx=STATE.get('gapless_prepare_index')
    if idx is None:idx=STATE.get('selected_index')
    if idx is None:idx=0
    # Preserve the user's album preference (Gapless) while this playback run
    # temporarily uses normal track-to-track playback. The independent cache
    # warmer continues after start_normal cancels the stitch session.
    STATE['gapless_prepare_token']=STATE.get('gapless_prepare_token',0)+1
    STATE['gapless_prepare_state']='background'
    start_normal(int(idx))
    if VIEW.get('loaded') and VIEW.get('album_id')==STATE.get('album_id'):
        VIEW['mode']='gapless'
    return idx

def navigate(delta):
    # Queue v1 : le Renderer possède la file normale et son index courant.
    # Ne pas recréer la file à partir de l'index local, même en cas d'erreur.
    if (STATE.get('vq_active_host') and STATE.get('audio_output')!='android'
        and STATE.get('mode')=='normal'):
        if delta==0:return
        if delta not in (-1,1):
            raise RuntimeError('Navigation Virtuoso Queue v1 : direction invalide')
        action='queue.next' if delta==1 else 'queue.previous'
        try:
            sent=_vq_remote_command(action)
        except Exception as e:
            raise RuntimeError(f'Navigation Renderer Virtuoso impossible : {e}') from e
        if not sent:
            raise RuntimeError('Navigation Renderer Virtuoso indisponible : commande non transmise')
        return
    if (STATE.get('audio_engine')=='virtuoso' and STATE.get('audio_output')=='android'
        and STATE.get('mode')=='gapless'):
        gi=current_logical_index()
        target=max(0,min(len(STATE['items'])-1,gi+int(delta)))
        if target!=gi:
            start_track(target)  # New stitched session; native USB has no PCM seek yet.
        return
    if STATE.get('audio_engine')=='virtuoso' and STATE.get('audio_output')=='android':
        r=json.loads(str(_usb_engine_class().navigateLibraryQueue(int(delta))))
        if not r.get('ok'):raise RuntimeError(r.get('error','Navigation USB refusée'))
        return
    gi=current_logical_index(); target=max(0,min(len(STATE["items"])-1,gi+int(delta)))
    if target==gi:return
    if STATE["mode"]=="normal":start_normal(target)
    else:
        if delta>0 and target==gi+1 and not next_ready(gi):raise RuntimeError("NEXT_NOT_READY")
        start_gapless(target,True)

def set_mode(mode):
    if mode not in ("normal","gapless"):return
    STATE["mode"]=mode; save_mode(STATE["album_id"],mode); print("[Mode]",mode)

HTML=r'''<!doctype html><html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>FredPlayer</title><style>
:root{color-scheme:dark}*{box-sizing:border-box}body{margin:0;background:#0c0d0f;color:#f2f2f2;font-family:system-ui,-apple-system,sans-serif}
.wrap{max-width:980px;margin:auto;padding:28px}.top{display:flex;gap:22px;align-items:flex-start}.cover{width:220px;aspect-ratio:1;border-radius:18px;object-fit:cover;background:#17191d}
.info{flex:1}.eyebrow{opacity:.55;text-transform:uppercase;letter-spacing:.12em;font-size:.75rem}.album{font-size:clamp(2rem,5vw,3.6rem);font-weight:750;line-height:1.02;margin:8px 0}.artist{font-size:1.2rem;opacity:.72}
.modebox{display:flex;align-items:center;gap:12px;margin-top:24px}.mode{padding:7px 11px;border:1px solid #3d4148;border-radius:999px;font-size:.82rem;letter-spacing:.06em}
.action{border:1px solid #555b64;background:#202329;color:#fff;border-radius:10px;padding:10px 14px;cursor:pointer}.action:hover{background:#292d34}
.tracks{margin-top:30px;border-top:1px solid #2b2e33}.track{display:grid;grid-template-columns:52px 1fr 72px;gap:8px;align-items:center;padding:13px 8px;border-bottom:1px solid #24272b;cursor:pointer;border-radius:8px}
.track:hover{background:#17191d}.track.current{background:#1d2025}.num,.dur{opacity:.5}.dur{text-align:right}.title{font-weight:560}
.player{position:sticky;bottom:0;margin-top:28px;background:rgba(20,22,25,.96);backdrop-filter:blur(10px);border:1px solid #30343a;border-radius:18px;padding:16px 18px;box-shadow:0 12px 50px #0008}
.now{display:flex;justify-content:space-between;gap:18px}.nowtitle{font-weight:650}.nowsub{opacity:.55;font-size:.9rem}.controls{display:flex;align-items:center;justify-content:center;gap:12px;margin-top:14px}
.c{width:52px;height:52px;border-radius:50%;border:1px solid #4a4e55;background:#23262b;color:#fff;font-size:18px;cursor:pointer}.c.main{width:62px;height:62px;background:#f1f1f1;color:#111}.c:disabled{opacity:.24;cursor:default}
.bar{height:6px;background:#30343a;border-radius:99px;overflow:hidden;margin-top:12px}.fill{height:100%;width:0;background:#ddd}.times{display:flex;justify-content:space-between;opacity:.5;font-size:.78rem;margin-top:5px}

.miniplayer{position:fixed;left:14px;right:14px;bottom:12px;height:64px;background:rgba(18,20,23,.96);backdrop-filter:blur(12px);border:1px solid #353a42;border-radius:14px;display:none;align-items:center;gap:12px;padding:8px 12px;z-index:25;box-shadow:0 10px 35px #0008;cursor:pointer}.miniplayer.show{display:flex}.miniart{width:46px;height:46px;border-radius:8px;object-fit:cover;background:#202329}.minitext{min-width:0;flex:1}.minititle{font-weight:700;line-height:1.18;display:-webkit-box;-webkit-box-orient:vertical;-webkit-line-clamp:2;overflow:hidden}.minisub{display:none}.minicontrols{display:flex;gap:6px}.minibtn{width:36px;height:36px;border-radius:50%;border:1px solid #474c54;background:#202329;color:#fff;cursor:pointer}.minibtn.main{background:#eee;color:#111}.minibtn{display:inline-flex;align-items:center;justify-content:center;padding:0;line-height:0;text-align:center;vertical-align:middle}.minibtn svg,.minibtn .transport-icon{display:block;width:24px;height:24px;flex:0 0 24px;pointer-events:none;margin:0;transform:none}.browse-note{margin-top:12px;padding:9px 11px;border:1px solid #343940;border-radius:10px;font-size:.82rem;opacity:.62}.filter-state-capsule{display:none;align-items:center;justify-content:center;width:38px;height:30px;margin-left:20px;padding:0;border:1px solid #3b4047;border-radius:999px;background:#1a1d22;color:#d9dde3;cursor:pointer;box-shadow:inset 0 0 0 1px rgba(255,255,255,.02);transition:background .18s,border-color .18s,transform .18s,opacity .18s;position:relative}.filter-state-capsule.show{display:inline-flex}.filter-state-capsule:hover{background:#22262c;border-color:#505761;transform:translateY(-1px)}.filter-state-capsule .funnel-icon{position:relative;width:18px;height:18px;display:block}.filter-state-capsule .funnel-icon:before{content:'';position:absolute;left:2px;top:3px;width:0;height:0;border-left:7px solid transparent;border-right:7px solid transparent;border-top:8px solid currentColor}.filter-state-capsule .funnel-icon i{position:absolute;left:7px;top:10px;width:4px;height:6px;background:currentColor;border-radius:0 0 1px 1px}.filter-state-capsule .funnel-icon:after{content:'';position:absolute;left:1px;top:8px;width:17px;height:2px;border-radius:2px;background:#1a1d22;transform:rotate(48deg);transform-origin:center}.filter-state-capsule.off .funnel-icon:after{display:none}.filter-state-capsule:hover .funnel-icon:after{background:#22262c}.lyrics-track-title{text-align:center;font-weight:800;font-size:1.16rem;line-height:1.25;margin:0 auto 14px;max-width:760px;padding:0 8px}.lyrics-track-title+.lyrics-source{margin-top:-2px}
.toast{position:fixed;left:50%;bottom:112px;transform:translateX(-50%) translateY(10px);background:#272a30;border:1px solid #454a53;padding:10px 14px;border-radius:11px;opacity:0;pointer-events:none;transition:.18s}.toast.show{opacity:1;transform:translateX(-50%) translateY(0)}
@media(max-width:650px){.wrap{padding:18px}.top{display:block}.cover{width:160px}.album{font-size:2.2rem}.track{grid-template-columns:42px 1fr 58px}}

/* 14v — vue Albums d'un artiste :
   commandes sur la première ligne, nom de l'artiste centré dessous. */
body.fp-artist-albums-view .head{
  display:grid;
  grid-template-columns:minmax(0,1fr) auto minmax(0,1fr);
  grid-template-rows:auto auto;
  column-gap:8px;
  row-gap:7px;
  align-items:center;
}
body.fp-artist-albums-view .top-center{
  grid-column:2;
  grid-row:1;
  position:static;
  left:auto;
  transform:none;
  justify-self:center;
}
body.fp-artist-albums-view .top-right{
  grid-column:3;
  grid-row:1;
  justify-self:end;
}
body.fp-artist-albums-view .head-identity{
  grid-column:1 / -1;
  grid-row:2;
  justify-self:center;
  text-align:center;
  min-width:0;
  max-width:92%;
}
body.fp-artist-albums-view .brand{
  font-size:clamp(1.05rem,2.1vw,1.35rem);
  line-height:1.12;
  white-space:normal;
  overflow-wrap:anywhere;
  text-align:center;
}
body.fp-artist-albums-view .version,
body.fp-artist-albums-view .crumb{
  display:none;
}


/* 14w — albums : même densité visuelle que le mur Artistes */
body.fp-artist-albums-view .album-grid{
  grid-template-columns:repeat(4,minmax(0,1fr))!important;
  gap:10px;
}
body.fp-artist-albums-view .album-grid .ct{
  font-size:.82rem;
  line-height:1.15;
  margin-top:6px;
}
@media(min-width:700px){
  body.fp-artist-albums-view .album-grid{
    grid-template-columns:repeat(5,minmax(0,1fr))!important;
    gap:12px;
  }
  body.fp-artist-albums-view .album-grid .ct{font-size:.88rem}
}
body.fp-artist-albums-view .album-sort-top{
  display:inline-flex;
  align-items:center;
  justify-content:center;
  min-width:64px;
  white-space:nowrap;
}


/* 14x — finitions usage quotidien */

/* Vue Albums : navigation franchement alignée à gauche. */
body.fp-artist-albums-view .top-center{
  grid-column:1 / 3 !important;
  justify-self:start !important;
  left:auto !important;
  transform:none !important;
}

/* Lecture portrait / écran étroit : pochette réellement centrée. */
body.force-portrait.fp-album-view .cover-shell,
body.fp-album-view:not(.force-landscape) .cover-shell{
  float:none !important;
  width:min(58vw,320px) !important;
  max-width:320px !important;
  margin-left:auto !important;
  margin-right:auto !important;
}

/* Playlist / paroles : zone de scroll indépendante, pochette conservée à l'écran. */
body.fp-album-view:not(.force-landscape) #sidepanel{
  max-height:42dvh;
  overflow-y:auto;
  overscroll-behavior:contain;
  scrollbar-gutter:stable;
  padding-right:4px;
}
body.fp-album-view:not(.force-landscape) .side{
  min-height:0;
}

/* En-tête rétractable au scroll de Playlist/Paroles. */
body.fp-album-view .head,
body.fp-album-view .mode-row{
  transition:opacity .18s ease,max-height .22s ease,margin .22s ease,padding .22s ease;
}
body.fp-album-view.player-scroll-compact .head{
  opacity:0;
  max-height:0;
  overflow:hidden;
  margin-bottom:0;
  padding-top:0;
  pointer-events:none;
}
body.fp-album-view.player-scroll-compact .mode-row{
  opacity:0;
  max-height:0;
  overflow:hidden;
  margin:0;
  pointer-events:none;
}

/* En paysage, la zone droite était déjà scrollable : on garde la même logique de masquage. */
body.fp-album-view.player-scroll-compact.force-landscape .player-layout{
  height:calc(100dvh - 80px);
  max-height:calc(100dvh - 80px);
}


/* Beta-AddUPnP1 — découverte UPnP/DLNA */
.upnp-backdrop{position:fixed;inset:0;background:#000a;display:none;align-items:center;justify-content:center;z-index:120;padding:18px}.upnp-backdrop.show{display:flex}.upnp-dialog{width:min(720px,96vw);max-height:82dvh;overflow:auto;background:#121519;border:1px solid #3b4047;border-radius:18px;box-shadow:0 24px 80px #000d;padding:18px}.upnp-head{display:flex;gap:12px;align-items:center;margin-bottom:14px}.upnp-head h2{margin:0;font-size:1.35rem}.upnp-head .spacer{flex:1}.upnp-close,.upnp-scan{border:1px solid #3b4047;background:#1b1f24;color:#eee;border-radius:10px;padding:9px 12px;cursor:pointer}.upnp-scan{background:var(--accent);border-color:var(--accent)}.upnp-scan:disabled{opacity:.55;cursor:wait}.upnp-section{margin-top:16px}.upnp-section-title{font-size:.78rem;text-transform:uppercase;letter-spacing:.09em;opacity:.55;margin:0 0 8px}.upnp-device{display:grid;grid-template-columns:1fr auto;gap:6px 14px;padding:12px 13px;margin:7px 0;border:1px solid #30353b;border-radius:12px;background:#171a1f}.upnp-name{font-weight:750}.upnp-kind{font-size:.74rem;opacity:.45;align-self:center}.upnp-meta{grid-column:1/-1;font-size:.78rem;opacity:.58;overflow-wrap:anywhere}.upnp-empty{opacity:.5;padding:10px 2px}.upnp-status{font-size:.82rem;opacity:.65;margin-top:10px}

/* APK_03 — portrait smartphone : gagner de la hauteur sans tasser l'interface. */
.cover-nav-row{display:block}.mobile-player-nav{display:none}
@media(max-width:700px) and (orientation:portrait){
  body.fp-album-view:not(.force-landscape) .wrap{padding-top:8px !important}
  body.fp-album-view:not(.force-landscape) .head{margin-bottom:8px !important}
  body.fp-album-view:not(.force-landscape) .mode-row{margin:0 0 7px !important}
  body.fp-album-view:not(.force-landscape) .cover-nav-row{
    display:flex !important;
    align-items:flex-start;
    justify-content:center;
    gap:12px;
    width:100%;
  }
  body.fp-album-view:not(.force-landscape) .cover-nav-row .cover-shell{
    float:none !important;
    width:min(56vw,300px) !important;
    max-width:300px !important;
    margin:0 !important;
    flex:1 1 auto;
  }
  body.fp-album-view:not(.force-landscape) .mobile-player-nav{
    display:flex !important;
    flex:0 0 min(32vw,132px);
    flex-direction:column;
    gap:8px;
    padding-top:0;
  }
  body.fp-album-view:not(.force-landscape) .mobile-player-nav .tab{
    width:100%;
    min-height:40px;
    padding:7px 8px;
    border-radius:10px;
    text-align:center;
  }
  body.fp-album-view:not(.force-landscape) .tabs{
    display:flex !important;
    align-items:center;
    justify-content:center;
    gap:10px;
    width:100%;
    margin:10px 0 8px !important;
  }
  body.fp-album-view:not(.force-landscape) .tabs .disc-label,
  body.fp-album-view:not(.force-landscape) .tabs .desktop-player-nav{
    display:none !important;
  }
  body.fp-album-view:not(.force-landscape) .tabs .content-tab{
    width:auto !important;
    min-width:104px;
    padding:8px 16px;
  }
  body.fp-album-view:not(.force-landscape) .side{margin-top:8px !important}
}
</style></head><body><div id="fpSplash" class="fp-splash" aria-hidden="true"><div class="fp-splash-inner"><div class="fp-splash-name">MP3F</div><div class="fp-splash-tagline">MelomaniaPlayer3F — Form, Fun &amp; Function · Beta5.11 · APK_0.965-10</div></div></div><div class="wrap">
<div class="top"><img id="cover" class="cover"><div class="info"><div class="eyebrow">FredPlayer • Album</div><div id="album" class="album">—</div><div id="artist" class="artist">—</div>
<div class="modebox"><div id="mode" class="mode">MODE : NORMAL</div><button id="toggle" class="action" onclick="toggleMode()">Lecture gapless</button></div></div></div>
<div id="tracks" class="tracks"></div>
<div class="player"><div class="now"><div><div id="nowtitle" class="nowtitle">Aucune lecture</div><div id="nowsub" class="nowsub">—</div></div><div id="state" class="nowsub">—</div></div>
<div id="progressbar" class="bar" title="Cliquer pour se déplacer dans la piste"><div id="fill" class="fill"></div></div>
<div class="controls"><button class="c" onclick="prev()">⏮</button><button id="pp" class="c main" onclick="playpause()">▶</button><button class="c main" onclick="stopit()">■</button><button id="next" class="c" onclick="nextTrack()">⏭</button></div></div>
</div><div id="toast" class="toast">Préparation de la piste suivante…</div>
<script>
let info=null,lastIndex=-1;
const fmt=s=>{s=Math.max(0,Math.floor(Number(s)||0));return Math.floor(s/60)+':'+String(s%60).padStart(2,'0')};
const esc=s=>String(s??'').replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
function showToast(t){toast.textContent=t;toast.classList.add('show');setTimeout(()=>toast.classList.remove('show'),1600)}
async function init(){info=await(await fetch('/api/album')).json();album.textContent=info.album;artist.textContent=info.artist;cover.src=info.art||'';renderTracks();await update()}
function renderTracks(){tracks.innerHTML=info.tracks.map((t,i)=>`<div id="tr${i}" class="track" onclick="start(${i})"><div class="num">${i+1}</div><div class="title">${esc(t.title)}</div><div class="dur">${fmt(t.duration)}</div></div>`).join('')}
async function seekFromBar(ev){
 const bar=document.getElementById('progressbar');
 if(!bar||!lastState||!lastState.active)return;
 if((lastState.mode||'normal')==='gapless'){showToast('Seek ou Gapless ? Il faut choisir…');return}
 if(bar.dataset.seekBusy==='1')return;
 bar.dataset.seekBusy='1';bar.style.cursor='wait';
 const rect=bar.getBoundingClientRect();
 const ratio=Math.max(0,Math.min(1,(ev.clientX-rect.left)/Math.max(1,rect.width)));
 const seconds=ratio*Math.max(0,lastState.duration||0);
 // Retour visuel immédiat : la barre suit le clic sans attendre le prochain polling.
 fill.style.width=(ratio*100)+'%';
 pos.textContent=fmt(seconds);
 try{
   const r=await fetch('/api/seek',{
     method:'POST',
     headers:{'Content-Type':'application/json'},
     body:JSON.stringify({seconds:seconds})
   });
   if(!r.ok){
     let j={};try{j=await r.json()}catch(e){}
     toastMsg(j.error||'Seek impossible sur ce renderer');
   }
 }catch(e){
   toastMsg('Seek impossible');
 }
 setTimeout(update,120);
 setTimeout(()=>{bar.dataset.seekBusy='0';bar.style.cursor='pointer'},900);
}
async function toggleMode(){let s=await(await fetch('/api/mode')).json();let target=s.mode==='normal'?'gapless':'normal';await fetch('/api/mode',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({mode:target})});await update()}
async function start(i){await fetch('/api/start',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({index:i})});await update()}
async function prev(){await fetch('/api/nav',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({delta:-1})});await update()}
async function nextTrack(){let s=await(await fetch('/api/state')).json();if(!s.next_ready){showToast('Préparation de la piste suivante…');return}let r=await fetch('/api/nav',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({delta:1})});if(!r.ok)showToast('Préparation de la piste suivante…');await update()}
async function playpause(){await fetch('/api/playpause',{method:'POST'});pp.textContent=pp.textContent==='⏸'?'▶':'⏸';setTimeout(update,180)}
async function stopit(){await fetch('/api/stop',{method:'POST'});await update()}
async function update(){if(adaptiveMode!=='off'){try{let _s=await fetch('/api/state',{cache:'no-store'}).then(r=>r.json());if(_s&&_s.art)applyAdaptiveFromArt(_s.art)}catch(e){}}try{let s=await(await fetch('/api/state',{cache:'no-store'})).json();lastState=s;updateVuTech(s);let stt=document.getElementById('sideTrackTitle');if(stt)stt.textContent=(s&&s.active&&s.album_id===albumInfo.album_id&&s.title)?s.title:((albumInfo&&albumInfo.items&&albumInfo.items[0])?albumInfo.items[0].title:'');if(albumInfo&&s.active&&s.album_id===albumInfo.album_id){let lk=albumInfo.album_id+'|playing|'+(Number(s.index)||0);if(lk!==lyricsAvailabilityKey)updateLyricsAvailability(true)}if(sideMode==='lyrics'&&albumInfo&&s.active&&s.album_id===albumInfo.album_id&&(lyricsIndex!==Number(s.index)||lyricsAlbumId!==albumInfo.album_id)){lyricsIndex=-1;loadLyrics(true)}let mini=document.getElementById('miniplayer');let miniProgress=document.getElementById('miniProgress');if(s.active){mini.classList.add('show');miniart.src=s.art||'';minititle.textContent=s.title||'—';minisub.textContent='';minipp.textContent=s.transport==='PLAYING'?'⏸':'▶';if(miniProgress)miniProgress.style.width=(100*Math.min(1,(Number(s.pos)||0)/Math.max(.01,Number(s.duration)||0)))+'%';let miniElapsed=document.getElementById('miniElapsed'),miniRemaining=document.getElementById('miniRemaining');if(miniElapsed)miniElapsed.textContent="−"+fmtTime(Math.max(0,(Number(s.duration)||0)-(Number(s.pos)||0)));if(miniRemaining)miniRemaining.textContent=fmtTime(s.duration);let md=document.getElementById('miniDuration');if(md)md.textContent=fmtTime(s.pos)}else if(view==='album'&&albumInfo){mini.classList.add('show');miniart.src=albumInfo.art||'';minititle.textContent=(albumInfo.items&&albumInfo.items[0]?albumInfo.items[0].title:albumInfo.album)||'—';minisub.textContent='';minipp.textContent='▶';if(miniProgress)miniProgress.style.width='0%';let miniElapsed=document.getElementById('miniElapsed'),miniRemaining=document.getElementById('miniRemaining');if(miniElapsed)miniElapsed.textContent='−0:00';if(miniRemaining)miniRemaining.textContent='0:00';let md=document.getElementById('miniDuration');if(md)md.textContent='0:00'}else{mini.classList.remove('show');if(miniProgress)miniProgress.style.width='0%';let miniElapsed=document.getElementById('miniElapsed'),miniRemaining=document.getElementById('miniRemaining');if(miniElapsed)miniElapsed.textContent='−0:00';if(miniRemaining)miniRemaining.textContent='0:00';let md=document.getElementById('miniDuration');if(md)md.textContent='0:00'}if(view!=='album'||!document.getElementById('mode'))return;let sameAlbum=!!(s.album_id&&albumInfo&&s.album_id===albumInfo.album_id);let pb=document.getElementById('progressbar'),pf=document.getElementById('fill'),pp=document.getElementById('pos'),pd=document.getElementById('dur');if(pf)pf.style.width=(100*Math.min(1,(Number(s.pos)||0)/Math.max(.01,Number(s.duration)||0)))+'%';if(pp)pp.textContent=fmtTime(s.pos);if(pd)pd.textContent=fmtTime(s.duration);let gp=document.getElementById('gaplessPrep'),gpt=document.getElementById('gaplessPrepTitle'),gpd=document.getElementById('gaplessPrepDetail'),ln=document.getElementById('listenNow');if(gp){let ps=s.gapless_prepare_state||((albumInfo.mode||'normal')==='gapless'?'needed':'idle');gp.className='gapless-prep '+ps+((albumInfo.mode||'normal')==='gapless'?' show':'');let rn=s.renderer_name||'renderer';if(ps==='preparing'){gpt.textContent='Gapless en préparation';gpd.textContent=`Couture pour ${rn}… ${Math.floor(Number(s.gapless_prepare_seconds)||0)} s`;ln.style.display='inline-block'}else if(ps==='background'){gpt.textContent='Gapless en préparation';gpd.textContent=`${rn} lit maintenant avec un petit blanc ; le cache Gapless continue de se remplir.`;ln.style.display='none'}else if(ps==='ready'){gpt.textContent='Gapless prêt';gpd.textContent=`Préparation disponible pour ${rn}.`;ln.style.display='none'}else if(ps==='error'){gpt.textContent='Préparation Gapless interrompue';gpd.textContent=s.gapless_prepare_error||'Erreur de préparation';ln.style.display='none'}else{gpt.textContent='Gapless à préparer';gpd.textContent=`La couture sera préparée pour ${rn} au lancement.`;ln.style.display='none'}}mode.textContent='MODE : '+(albumInfo.mode||'normal').toUpperCase();toggle.textContent=(albumInfo.mode||'normal')==='normal'?'Lecture gapless':'Lecture normale';if(!sameAlbum){pstate.textContent=s.active?'AUTRE ALBUM EN LECTURE':'STOPPED';document.querySelectorAll('.fp-track').forEach(x=>x.classList.remove('fp-current','fp-past','fp-paused'));lastIndex=-1;return}mode.textContent='MODE : '+s.mode.toUpperCase();toggle.textContent=s.mode==='normal'?'Lecture gapless':'Lecture normale';pstate.textContent=s.transport==='PAUSED_PLAYBACK'?'PAUSED':(s.transport||'');updateTrackVisualState(s);lastIndex=s.active?s.index:-1}catch(e){}}
setInterval(update,500);init();
</script></body></html>'''

class LegacyAlbumHandler(http.server.BaseHTTPRequestHandler):
    def log_message(self,fmt,*args):
        if getattr(self,'path','').startswith("/album.flac"):print("[HTTP]",fmt%args)
    def sendb(self,data,ctype="application/json; charset=utf-8",code=200):
        self.send_response(code);self.send_header("Content-Type",ctype);self.send_header("Content-Length",str(len(data)));self.end_headers();self.wfile.write(data)
    def send_json(self,obj,code=200):self.sendb(json.dumps(obj,ensure_ascii=False).encode(),code=code)
    def do_GET(self):
        p=urllib.parse.urlparse(self.path)
        if p.path=="/":return self.sendb(HTML.encode(),"text/html; charset=utf-8")
        if p.path=="/api/album":
            tracks=[{"title":it["title"],"duration":STATE["metas"][i][2]["total"]/STATE["sample_rate"]} for i,it in enumerate(STATE["items"])]
            return self.send_json({"album":STATE["album_title"],"artist":STATE["album_artist"],"art":STATE["album_art"],"tracks":tracks})
        if p.path=="/api/mode":return self.send_json({"mode":STATE["mode"]})
        if p.path=="/api/state":
            gi,tp,dur=logical_position();it=STATE["items"][gi] if STATE["items"] else {}
            nr=(gi+1<len(STATE["items"])) and (STATE["mode"]=="normal" or next_ready(gi))
            return self.send_json({"index":gi,"count":len(STATE["items"]),"title":it.get("title",""),"artist":it.get("artist",""),
                "album":it.get("album",""),"pos":tp,"duration":dur,"transport":transport_state(),"mode":STATE["mode"],"next_ready":nr})
        if p.path=="/album.flac":
            q=urllib.parse.parse_qs(p.query);g=int(q.get("g",[0])[0]);sess=STATE.get("session")
            if not sess or sess.generation!=g:return self.send_error(410)
            self.send_response(200);self.send_header("Content-Type","audio/flac");self.send_header("Transfer-Encoding","chunked");self.send_header("Connection","close");self.end_headers();pos=0
            try:
                while True:
                    with sess.cv:
                        while sess.written<=pos and not sess.done:sess.cv.wait(.25)
                        if sess.error or sess.cancelled:return
                        avail=sess.written;done=sess.done
                    if avail>pos:
                        take=min(256*1024,avail-pos)
                        with sess.path.open("rb") as f:f.seek(pos);data=f.read(take)
                        if data:
                            self.wfile.write(("%X\r\n"%len(data)).encode());self.wfile.write(data);self.wfile.write(b"\r\n");self.wfile.flush();pos+=len(data);continue
                    if done:self.wfile.write(b"0\r\n\r\n");self.wfile.flush();return
            except (BrokenPipeError,ConnectionResetError):return
        self.send_error(404)
    def do_POST(self):
        n=int(self.headers.get("Content-Length","0"));body={}
        if n:
            try:body=json.loads(self.rfile.read(n) or b"{}")
            except:body={}
        try:
            if self.path=="/api/mode":set_mode(body.get("mode","normal"));return self.send_json({"ok":True,"mode":STATE["mode"]})
            if self.path=="/api/start":start_track(int(body.get("index",0)));return self.send_json({"ok":True,"cached":bool(STATE.get("gapless_start_cached"))})
            if self.path=="/api/nav":navigate(int(body.get("delta",0)));return self.send_json({"ok":True})
            if self.path=="/api/playpause":playpause_ca();return self.send_json({"ok":True})
            if self.path=="/api/stop":stop_ca();return self.send_json({"ok":True})
        except RuntimeError as e:
            if str(e)=="NEXT_NOT_READY":return self.send_json({"ok":False,"error":"next_not_ready"},409)
            return self.send_json({"ok":False,"error":str(e)},500)
        except Exception as e:return self.send_json({"ok":False,"error":repr(e)},500)
        self.send_error(404)


def load_album(album_id):
    """Charge un album pour l'affichage uniquement.
    La lecture en cours reste intacte.
    """
    with STATE["library_lock"]:
        d=album_details(album_id)
        items=d["tracks"]
        if not items:
            raise RuntimeError("Album vide")
        # Certains MediaServers exposent bien DiscNumber, d'autres non.
        # Si le disque n'est pas explicite, on détecte un nouveau CD lorsque
        # la numérotation des pistes repart à 1 / diminue.
        explicit_discs=[_num(it.get("disc"),0) for it in items]
        ca_decoded=[decode_ca_track_number(it.get("track")) for it in items]
        has_ca_disc_pattern=any(ok and disc>1 for disc,tr,ok in ca_decoded)

        for pos,it in enumerate(items):
            disc_related={k:v for k,v in (it.get("extra") or {}).items()
                          if any(word in k.casefold() for word in ("disc","partofset","set"))}
            ca_disc,ca_track,ca_ok=ca_decoded[pos]
            print(f"[DiscDiag] {pos+1:02d}. {it.get('title','')} | track={it.get('track','')!r} | disc brut={it.get('disc','')!r} | DXXX={ca_ok} -> CD{ca_disc if ca_ok else '-'} piste {ca_track if ca_ok else '-'} | champs={disc_related}")

        has_explicit_multi=any(d>1 for d in explicit_discs)
        inferred_disc=1
        prev_track=0
        for pos,it in enumerate(items):
            raw_tr=_num(it.get("track"),pos+1)
            disc_no=_num(it.get("disc"),0)
            ca_disc,ca_track,ca_ok=ca_decoded[pos]

            if has_explicit_multi:
                it["_display_disc"]=disc_no or 1
                it["_display_track"]=raw_tr
            elif has_ca_disc_pattern and ca_ok:
                it["_display_disc"]=ca_disc
                it["_display_track"]=ca_track
            else:
                if pos>0 and raw_tr>0 and prev_track>0 and raw_tr<=prev_track:
                    inferred_disc+=1
                it["_display_disc"]=inferred_disc
                it["_display_track"]=raw_tr
            prev_track=raw_tr

        decorated=[]
        for pos,it in enumerate(items):
            decorated.append((_num(it.get("_display_disc"),1),
                              _num(it.get("_display_track",it.get("track")),pos+1),
                              pos,it))
        decorated.sort(key=lambda x:(x[0],x[1],x[2]))
        items=[x[3] for x in decorated]

        VIEW["album_id"]=album_id
        VIEW["items"]=items
        VIEW["album_title"]=d["title"] or next((x["album"] for x in items if x["album"]),items[0]["title"])
        VIEW["album_artist"]=d["artist"] or next((x["albumartist"] or x["artist"] for x in items if x["albumartist"] or x["artist"]),"")
        VIEW["album_art"]=d["art"] or next((x["art"] for x in items if x["art"]),"")
        VIEW["album_year"]=str(d.get("year","")) if d.get("year") not in (None,9999,"9999") else ""
        if not VIEW["album_year"]:
            VIEW["album_year"]=direct_album_year(album_id,d)
        VIEW["mode"]=load_modes().get(album_id,"normal")
        VIEW["loaded"]=True

        print(f"\n[Vue] {VIEW['album_title']} — {len(items)} pistes (lecture inchangée)")
        print(f"[Vue] mode mémorisé : {VIEW['mode'].upper()}")

def activate_view_for_playback():
    """Active l'album affiché au moment où l'utilisateur lance une piste."""
    if not VIEW.get("loaded") or not VIEW.get("items"):
        raise RuntimeError("Aucun album affiché")

    hard_stop()

    STATE["album_id"]=VIEW["album_id"]
    STATE["items"]=list(VIEW["items"])

    # Cache Gapless persistant : on conserve les fichiers déjà récupérés
    # pour les lectures futures du même album.
    STATE["cache_dir"]=prepare_gapless_cache(STATE["album_id"],STATE["items"])
    STATE["gapless_cache_ready"]=bool(STATE["items"]) and all((STATE["cache_dir"]/f"{i:03d}.flac").exists() for i in range(len(STATE["items"])))
    STATE["gapless_start_cached"]=False
    STATE["cache_events"]={}
    STATE["plan_cache"]={}
    STATE["metas"]=[None]*len(STATE["items"])
    STATE["sample_rate"]=0
    STATE["album_title"]=VIEW["album_title"]
    STATE["album_artist"]=VIEW["album_artist"]
    STATE["album_art"]=VIEW["album_art"]
    STATE["album_year"]=VIEW.get("album_year","")
    STATE["mode"]=VIEW["mode"]
    STATE["normal_index"]=0
    STATE["selected_index"]=None
    STATE["last_logical_index"]=None
    print(f"[Lecture] album activé : {STATE['album_title']}")


def ensure_track_meta(index):
    if STATE['metas'][index] is not None:
        return STATE['metas'][index]
    it=STATE['items'][index]
    print(f"[Analyse] {index+1:02d}. {it['title']}")
    try:
        meta_url=it['url']
        if str(meta_url).startswith('content://'):
            bridge=_android_local_bridge()
            if bridge is None:raise RuntimeError('Gapless local : pont SAF indisponible')
            name=str(it.get('file_name') or it.get('title') or f"track-{index+1}.flac")
            local_path=str(bridge.materializeContentUri(str(meta_url),name))
            meta_url=Path(local_path).resolve().as_uri()
            print(f"[Gapless SAF] métadonnées locales piste {index+1:02d}")
        if str(meta_url).lower().startswith('smb://'):
            bridge=_android_smb_bridge()
            if bridge is None: raise RuntimeError('Pont SMB Android indisponible')
            prefix=str(bridge.materializeSmbPrefix(str(meta_url),4*1024*1024))
            meta_url=Path(prefix).resolve().as_uri()
            print(f"[Gapless SMB] metadata locale piste {index+1:02d}")
        si,blocks,f=fetch_metadata(meta_url)
        STATE['metas'][index]=(si,blocks,f)
        if not STATE['sample_rate']:
            STATE['sample_rate']=f['sample_rate']
        print(f"[Analyse] OK — {f['sample_rate']} Hz / {f['bps']} bit / {f['total']/f['sample_rate']:.1f}s")
        return STATE['metas'][index]
    except Exception as e:
        print(f"[Analyse] ECHEC piste {index+1:02d} — {it['title']} — {e!r}")
        raise

def ensure_gapless_meta_from(start_index):
    ref=None
    for i in range(start_index,len(STATE['items'])):
        si,blocks,f=ensure_track_meta(i)
        if ref is None:
            ref=f
        else:
            for k in ('sample_rate','channels','bps'):
                if f[k]!=ref[k]:
                    raise RuntimeError(f'Format différent piste {i+1}: {k}')
    STATE['sample_rate']=ref['sample_rate']
    return ref

def tags_for_ui(item):
    # Le scanner FLAC fournit les commentaires Vorbis authentiques ; les autres
    # formats/sources ne fournissent que les champs réellement transmis.
    tags={}
    raw=item.get('tags')
    if isinstance(raw,dict):
        for k,v in raw.items():
            if k and v is not None and str(v).strip() and k.upper() not in ('METADATA_BLOCK_PICTURE','COVERART','COVERARTMIME'):
                tags[str(k).upper()]=str(v)
    fieldmap={'title':'TITLE','artist':'ARTIST','albumartist':'ALBUMARTIST','album':'ALBUM',
              'date':'DATE','genre':'GENRE','track':'TRACKNUMBER','disc':'DISCNUMBER',
              'composer':'COMPOSER','conductor':'CONDUCTOR','label':'LABEL',
              'orchestra':'ORCHESTRA','comment':'COMMENT'}
    for field,key in fieldmap.items():
        v=item.get(field)
        if key not in tags and v is not None and str(v).strip() and str(v) not in ('(sans album)','(artiste inconnu)'):
            tags[key]=str(v)
    return tags

def tech_for_ui(index):
    it=STATE["items"][index]
    url=((it.get("file_name") or "")+" "+(it.get("url") or "")).lower()
    if ".flac" in url:
        codec="FLAC"
    elif ".wav" in url:
        codec="WAV"
    elif ".mp3" in url:
        codec="MP3"
    elif ".m4a" in url or ".aac" in url:
        codec="AAC"
    else:
        codec="Audio"

    bits=_num(it.get("bits_per_sample"),0)
    sr=_num(it.get("sample_frequency"),0)
    dur=duration_for_ui(index)
    size=_num(it.get("size"),0)
    bitrate=round((size*8/dur)/1000) if size and dur>0 else 0

    meta=STATE["metas"][index] if index < len(STATE.get("metas",[])) else None
    if meta:
        f=meta[2]
        bits=f.get("bps",bits)
        sr=f.get("sample_rate",sr)

    return {"codec":codec,"bits":bits,"sample_rate":sr,"bitrate":bitrate}

def item_duration_for_ui(item,meta=None):
    raw=item.get("duration","")
    if raw:
        try:
            parts=raw.split(":")
            if len(parts)==3:
                h=int(parts[0]); m=int(parts[1]); s=float(parts[2])
                return h*3600+m*60+s
        except: pass
    if meta:
        return meta[2]["total"]/meta[2]["sample_rate"]
    return 0.0

def item_tech_for_ui(item,meta=None):
    url=((item.get("file_name") or "")+" "+(item.get("url") or "")).lower()
    codec="FLAC" if ".flac" in url else ("WAV" if ".wav" in url else ("MP3" if ".mp3" in url else ("AAC" if (".m4a" in url or ".aac" in url) else "Audio")))
    bits=_num(item.get("bits_per_sample"),0)
    sr=_num(item.get("sample_frequency"),0)
    dur=item_duration_for_ui(item,meta)
    size=_num(item.get("size"),0)
    bitrate=round((size*8/dur)/1000) if size and dur>0 else 0
    if meta:
        f=meta[2]; bits=f.get("bps",bits); sr=f.get("sample_rate",sr)
    return {"codec":codec,"bits":bits,"sample_rate":sr,"bitrate":bitrate}

def duration_for_ui(index):
    raw=STATE['items'][index].get('duration','')
    if raw:
        try:
            h,m,s=[int(float(x)) for x in raw.split(':')]
            return h*3600+m*60+s
        except:
            pass
    meta=STATE['metas'][index]
    if meta:
        return meta[2]['total']/meta[2]['sample_rate']
    return 0.0

HTML_NAV=r'''<!doctype html><html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>FredPlayer — __FREDPLAYER_VERSION__</title>
<style>
:root{--bg:#0b0c0e;--accent:#8b1e2d;--panel:#121417;--muted:#8a8f97;--line:#2b2f35;--nav-bg:#0b0c0e;--nav-panel:#17191d;--nav-accent:#8b1e2d;--player-bg:#0b0c0e;--player-panel:#121417;--player-accent:#8b1e2d;--adaptive-mini-panel:#121417;--adaptive-mini-accent:#8b1e2d;color-scheme:dark}
*{box-sizing:border-box}body{margin:0;background:var(--nav-bg);color:#f3f3f3;font-family:system-ui,-apple-system,sans-serif;padding-bottom:98px}body.fp-album-view{background:var(--player-bg);--accent:var(--player-accent)}
.fp-splash{position:fixed;inset:0;z-index:9999;display:flex;align-items:center;justify-content:center;background:var(--bg);opacity:1;visibility:visible;transition:opacity .32s ease,visibility .32s ease}.fp-splash.hide{opacity:0;visibility:hidden;pointer-events:none}.fp-splash-inner{text-align:center;padding:24px}.fp-splash-name{font-size:clamp(2.4rem,10vw,5.2rem);font-weight:900;letter-spacing:.04em;line-height:1}.fp-splash-tagline{margin-top:12px;font-size:clamp(.78rem,2.6vw,1.05rem);opacity:.58;letter-spacing:.04em}
.wrap{max-width:1500px;margin:auto;padding:16px 22px 102px}.head{position:relative}.head{display:flex;justify-content:space-between;align-items:flex-start;gap:16px;margin-bottom:14px}
.brand{font-weight:800;font-size:1.45rem}.version{font-size:.72rem;opacity:.4;margin-top:4px}.crumb{font-size:.86rem;opacity:.5;margin-top:8px}.head-album{display:none;font-weight:800;line-height:1.02}body.fp-album-view .crumb{display:none}body.fp-artist-albums-view .version{display:none}body.fp-artist-albums-view .brand{font-size:clamp(1.75rem,2.7vw,2.45rem);line-height:1.05}
.top-center{position:absolute;left:50%;transform:translateX(-50%);display:flex;gap:8px;align-items:center}.top-right{display:flex;gap:8px;align-items:center;flex-wrap:wrap}.select,.btn{background:#171a1e;color:#fff;border:1px solid #3b4047;border-radius:10px;padding:9px 12px}
.btn{cursor:pointer}.btn.on{border-color:var(--accent);box-shadow:inset 0 0 0 1px var(--accent)}
.fp-library-wait{display:flex;align-items:center;justify-content:center;gap:10px;min-height:120px;text-align:center}.fp-library-wait .spin{width:16px;height:16px;border:2px solid #555;border-top-color:#ddd;border-radius:50%;display:inline-block;animation:fpspin .8s linear infinite;flex:0 0 auto}@keyframes fpspin{to{transform:rotate(360deg)}}.album-toolbar{display:flex;justify-content:flex-end;align-items:center;gap:8px;margin:0 0 12px}.album-toolbar .btn{padding:8px 11px;font-size:.82rem}.album-toolbar .btn.on{border-color:var(--accent);box-shadow:0 0 0 1px var(--accent) inset}.sort-glyph{width:14px;height:14px;display:inline-block;vertical-align:-2px;margin-left:5px;opacity:.72}.sort-glyph path{fill:none;stroke:currentColor;stroke-width:1.35;stroke-linecap:round;stroke-linejoin:round}.artist-album-sortbar{display:flex;justify-content:center;align-items:center;gap:8px;margin:0 0 14px;flex-wrap:wrap}.artist-album-sortbar .btn{min-width:145px;display:inline-flex;align-items:center;justify-content:center}.artist-album-sortbar .btn.on{border-color:var(--accent);box-shadow:0 0 0 1px var(--accent) inset}.queue-window{transition:background .18s ease,border-color .18s ease,box-shadow .18s ease}.queue-window.read-stop{background:#8d2028!important;border-color:#c43c48!important;color:#fff!important;box-shadow:0 0 0 1px #c43c4844!important}.queue-window.read-ready{background:#1f7a3d!important;border-color:#2fa85a!important;color:#fff!important;box-shadow:0 0 0 1px #2fa85a44!important}
/* APK_035 — Playlist interne MP3F */
.fp-track{grid-template-columns:18px 42px minmax(0,1fr) 58px 38px !important;align-items:center!important}
.track-add,.playlist-remove,.playlist-drag{border:1px solid var(--border);background:#1b1f24;color:inherit;border-radius:10px;min-width:34px;height:34px;font-weight:900;font-size:1.05rem;display:inline-flex;align-items:center;justify-content:center;cursor:pointer;touch-action:manipulation}
.track-add{font-size:1.2rem;line-height:1;padding:0;align-self:center;justify-self:end;margin:0}
.track-add:active,.playlist-remove:active,.playlist-drag:active{transform:scale(.96)}
.playlist-page{max-width:920px;margin:0 auto;padding:10px 4px 28px}.playlist-head{display:flex;align-items:end;justify-content:space-between;gap:16px;margin:6px 0 16px}.playlist-head h2{margin:0;font-size:1.35rem}.playlist-head p{margin:5px 0 0;color:var(--muted);font-size:.88rem}.playlist-list{display:flex;flex-direction:column;gap:7px}.playlist-row{display:grid;grid-template-columns:42px minmax(0,1fr) 42px;gap:8px;align-items:center;background:var(--panel);border:1px solid var(--border);border-radius:13px;padding:7px;transition:opacity .12s ease,transform .12s ease,border-color .12s ease}.playlist-row.dragging{opacity:.78;border-color:var(--accent);transform:scale(.995);z-index:5}.playlist-row.playlist-past{opacity:.46;filter:grayscale(.55)}.playlist-row.playlist-current{opacity:1;filter:none;border-color:var(--accent);background:color-mix(in srgb,var(--accent) 18%,var(--panel));box-shadow:inset 0 0 0 1px color-mix(in srgb,var(--accent) 55%,transparent)}.playlist-main{display:grid;grid-template-columns:34px minmax(0,1fr) 66px;gap:9px;align-items:center;text-align:left;background:transparent;border:0;color:inherit;padding:4px;min-width:0;cursor:pointer}.playlist-num{opacity:.55;text-align:center;font-weight:800}.playlist-text{min-width:0;display:flex;flex-direction:column}.playlist-text strong,.playlist-text small{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.playlist-text small{margin-top:3px;color:var(--muted);font-size:.76rem}.playlist-dur{text-align:right;opacity:.65;font-variant-numeric:tabular-nums}.playlist-remove{font-size:1.25rem}.playlist-drag{cursor:grab;touch-action:none}.playlist-drag:active{cursor:grabbing}.playlist-empty{text-align:center;color:var(--muted);padding:48px 14px;border:1px dashed var(--border);border-radius:16px;line-height:1.55}.playlist-empty small{opacity:.8}
.playlist-name-dialog-backdrop{position:fixed;inset:0;background:#000a;display:flex;align-items:center;justify-content:center;padding:18px;z-index:120}.playlist-name-dialog{width:min(430px,94vw);background:#14171b;border:1px solid #3b4047;border-radius:16px;padding:18px;box-shadow:0 24px 70px #000d}.playlist-name-dialog h3{margin:0 0 7px;font-size:1.12rem}.playlist-name-dialog p{margin:0 0 13px;color:var(--muted);font-size:.84rem;line-height:1.4}.playlist-name-dialog input{width:100%;border:1px solid #454b54;background:#0e1013;color:#f4f4f4;border-radius:11px;padding:11px 12px;font:inherit;outline:none}.playlist-name-dialog input:focus{border-color:var(--accent);box-shadow:0 0 0 1px var(--accent)}.playlist-name-dialog-actions{display:flex;justify-content:flex-end;gap:8px;margin-top:14px}
.playlist-toolbar{display:flex;gap:8px;flex-wrap:wrap;align-items:center;justify-content:flex-end}.playlist-toolbar .btn{min-width:92px}.playlist-name{display:flex;align-items:center;gap:7px;flex-wrap:wrap}.playlist-name .dirty-dot{width:7px;height:7px;border-radius:50%;background:var(--accent);display:inline-block}.playlist-library{max-width:920px;margin:0 auto;padding:10px 4px 28px}.playlist-library-head{display:flex;align-items:center;gap:10px;margin-bottom:18px}.playlist-library-head h2{margin:0;flex:1}.saved-playlist-section{margin-top:18px}.saved-playlist-section h3{font-size:.82rem;text-transform:uppercase;letter-spacing:.08em;opacity:.58;margin:0 0 9px}.saved-playlist-row{display:grid;grid-template-columns:minmax(0,1fr) auto;gap:10px;align-items:center;background:var(--panel);border:1px solid var(--border);border-radius:13px;padding:11px 12px;margin:7px 0}.saved-playlist-main{border:0;background:transparent;color:inherit;text-align:left;cursor:pointer;padding:0;min-width:0}.saved-playlist-main strong{display:block;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.saved-playlist-main small{display:block;margin-top:4px;color:var(--muted)}.saved-playlist-actions{display:flex;gap:6px}.saved-playlist-actions .btn{padding:7px 9px;font-size:.76rem}.automatic-reserved{border:1px dashed var(--border);border-radius:14px;padding:14px;color:var(--muted);line-height:1.5}.automatic-reserved strong{color:inherit}.automatic-reserved .auto-examples{font-size:.8rem;margin-top:5px;opacity:.78}@media(max-width:560px){.playlist-main{grid-template-columns:28px minmax(0,1fr) 54px}.playlist-row{grid-template-columns:38px minmax(0,1fr) 38px}.playlist-head{align-items:flex-start}.fp-track{grid-template-columns:14px 34px minmax(0,1fr) 50px 36px !important}}
.genre-section{margin:4px 0 24px}.genre-title{font-size:1.05rem;font-weight:800;margin:0 0 10px;padding-bottom:7px;border-bottom:1px solid #2a2d33}.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(150px,1fr));gap:14px 18px}.card{cursor:pointer}.thumb{width:100%;aspect-ratio:1;object-fit:cover;border-radius:14px;background:#17191d;border:1px solid #25282d}.ct{font-weight:650;margin-top:8px}.cs{opacity:.5;font-size:.84rem;margin-top:3px}.artist-view-toggle{display:none;width:40px;height:40px;min-width:40px;flex:0 0 40px;padding:0!important;border-radius:50%;align-items:center;justify-content:center;line-height:0}.artist-view-toggle svg{display:block;width:18px;height:18px;pointer-events:none}.artist-list{display:flex;flex-direction:column;gap:2px}.artist-row{display:flex;align-items:center;gap:14px;padding:8px 6px;border-bottom:1px solid #23262b;border-radius:10px;cursor:pointer;min-height:76px}.artist-row:hover{background:#17191d}.artist-list-thumb{width:62px;height:62px;flex:0 0 62px;object-fit:cover;border-radius:10px;background:#17191d;border:1px solid #25282d}.artist-list-name{font-weight:700;font-size:1rem;line-height:1.25;min-width:0;display:-webkit-box;-webkit-box-orient:vertical;-webkit-line-clamp:2;overflow:hidden}body.artist-portrait-wall .grid{grid-template-columns:repeat(4,minmax(0,1fr))!important;gap:10px}.artist-portrait-wall .ct{font-size:.82rem;line-height:1.15;margin-top:6px;display:-webkit-box;-webkit-box-orient:vertical;-webkit-line-clamp:2;overflow:hidden}@media(min-width:700px){body.artist-portrait-wall .grid{grid-template-columns:repeat(5,minmax(0,1fr))!important;gap:12px}.artist-portrait-wall .ct{font-size:.88rem}}
.album-backnav{display:flex;gap:8px;align-items:center;margin:0 0 14px}.album-backnav .btn{padding:8px 11px;font-size:.82rem}.album-backnav .spacer{flex:1}.player-layout{display:grid;grid-template-columns:minmax(350px,500px) 1px minmax(380px,1fr);gap:30px;align-items:start;min-height:0}
.player-now-meta{text-align:center;margin:2px 10px 10px;line-height:1.15;min-height:2.35em}.player-now-artist{font-size:clamp(.88rem,1.15vw,1rem);font-weight:750;overflow-wrap:anywhere}.player-now-album{margin-top:3px;font-size:clamp(.84rem,1.05vw,.96rem);font-weight:600;opacity:.76;overflow-wrap:anywhere}.mode-choice.on{border-color:var(--accent);box-shadow:inset 0 0 0 1px var(--accent);font-weight:800}.divider{background:var(--line)}.left{display:flex;flex-direction:column;min-width:0}.cover-shell{position:relative;width:calc(100% - 10px);max-width:calc(100% - 10px);aspect-ratio:1;align-self:center;isolation:isolate;margin:0 auto;overflow:visible}.cover{position:relative;z-index:2;width:100%;height:100%;aspect-ratio:1;object-fit:cover;border-radius:18px;background:transparent;display:block;box-sizing:border-box;box-shadow:0 12px 26px rgba(0,0,0,.15),0 2px 8px rgba(0,0,0,.08);-webkit-mask-image:url("data:image/svg+xml;utf8,<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 100 100'><defs><filter id='f' x='-10%25' y='-10%25' width='120%25' height='120%25' color-interpolation-filters='sRGB'><feGaussianBlur stdDeviation='0.95'/></filter></defs><rect x='1.5' y='1.5' width='97' height='97' rx='4.8' ry='4.8' fill='white' filter='url(%23f)'/></svg>");mask-image:url("data:image/svg+xml;utf8,<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 100 100'><defs><filter id='f' x='-10%25' y='-10%25' width='120%25' height='120%25' color-interpolation-filters='sRGB'><feGaussianBlur stdDeviation='0.95'/></filter></defs><rect x='1.5' y='1.5' width='97' height='97' rx='4.8' ry='4.8' fill='white' filter='url(%23f)'/></svg>");-webkit-mask-repeat:no-repeat;mask-repeat:no-repeat;-webkit-mask-size:100% 100%;mask-size:100% 100%;-webkit-mask-position:center;mask-position:center}

/* APK_058 — bandeau : temps à droite, infos techniques retirées */
.player-visual-toggle{position:absolute;right:10px;top:10px;z-index:8;border:1px solid rgba(255,255,255,.28);background:rgba(12,14,17,.76);backdrop-filter:blur(8px);color:#fff;border-radius:999px;width:48px;height:31px;padding:4px 7px;cursor:pointer;box-shadow:0 3px 12px #0006;display:flex;align-items:center;justify-content:center}.vu-toggle-icon{display:flex;gap:3px;align-items:center}.vu-toggle-icon i{display:block;position:relative;width:14px;height:10px;border:1px solid rgba(255,255,255,.8);border-radius:5px 5px 2px 2px;border-bottom-color:rgba(255,255,255,.35)}.vu-toggle-icon i:after{content:'';position:absolute;left:6px;bottom:1px;width:1px;height:8px;background:#fff;transform-origin:50% 100%;transform:rotate(31deg)}
/* APK_058: commandes sobres centrées sous la pochette et fenêtres d'informations */
body.fp-album-view .cover-nav-row{flex-direction:column;gap:0;justify-content:center}body.fp-album-view .cover-nav-row .cover-shell{flex-shrink:1;min-height:0}


.mpf3-volume{width:100%;max-width:var(--mpf3-cover-width,420px);margin:7px auto 2px;display:flex;align-items:center;gap:8px;color:var(--player-accent,#d8dbe0)}.mpf3-volume input{flex:1;min-width:0;accent-color:var(--player-accent,#d8dbe0)}.mpf3-volume span:last-child{font-size:.76rem;min-width:34px;text-align:right}.mpf3-volume[aria-disabled="true"]{opacity:.55}
.art-tools{display:flex;align-items:center;justify-content:center;gap:16px;margin:10px auto 5px;min-height:38px}.art-tools button{position:static!important;transform:none!important;width:40px;height:38px;min-width:40px;border-radius:10px;background:transparent;color:var(--player-accent,#d8dbe0);border:1px solid rgba(155,160,170,.35);display:grid;place-items:center;padding:7px;box-shadow:none;cursor:pointer}.art-tools button:hover{border-color:currentColor}.art-tools svg,.minibtn.main svg,.vu-power svg{display:block;pointer-events:none}.vu-tech{grid-template-columns:repeat(3,minmax(0,1fr))!important}.track-detail-overlay{position:fixed;inset:0;z-index:10050;background:rgba(0,0,0,.74);display:flex;align-items:center;justify-content:center;padding:20px}.track-detail-dialog{width:min(620px,100%);max-height:min(80vh,760px);overflow:auto;border:1px solid #4a5159;border-radius:16px;background:#171a1f;color:#f0f2f5;padding:18px;box-shadow:0 22px 70px #000a}.track-detail-header{display:flex;justify-content:space-between;align-items:center;margin-bottom:15px;gap:12px}.track-detail-header h2{margin:0;font-size:1.22rem}.track-detail-close{color:#fff;background:transparent;border:1px solid #5d626c;border-radius:8px;padding:6px 11px;cursor:pointer}.track-detail-row{display:grid;grid-template-columns:minmax(115px,38%) minmax(0,1fr);gap:12px;border-top:1px solid #ffffff17;padding:10px 2px;font-size:.91rem;overflow-wrap:anywhere}.track-detail-key{opacity:.65}.track-detail-value{white-space:pre-wrap}.minibtn.main{color:#1d1d1d!important}.minibtn.main svg{width:24px;height:24px}
.vu-view{display:none;position:relative;z-index:2;width:100%;height:100%;aspect-ratio:1;border-radius:18px;overflow:hidden;background:linear-gradient(145deg,#121212,#222 48%,#0d0d0d);box-shadow:0 12px 26px rgba(0,0,0,.24),inset 0 0 0 1px rgba(255,255,255,.09)}
.cover-shell.vu-on .cover{display:none}.cover-shell.vu-on .vu-view{display:grid;grid-template-rows:minmax(0,1fr) auto minmax(0,1fr);align-items:stretch;gap:3.2%;padding:6.2%;box-sizing:border-box}.cover-shell.vu-on .player-visual-toggle{background:rgba(102,23,36,.88);border-color:rgba(255,255,255,.42)}
.vu-meter{position:relative;min-height:0;border-radius:16px;background:linear-gradient(180deg,#e8dfbf 0%,#d5c8a2 67%,#b6a77c 100%);border:2px solid #313131;box-shadow:inset 0 2px 12px #fff8,inset 0 -6px 16px #665a3970,0 4px 12px #0008;overflow:hidden;transition:filter .22s ease,opacity .22s ease,background .22s ease}
.vu-meter::after{content:'';position:absolute;inset:0;background:radial-gradient(ellipse at 50% 104%,transparent 0 42%,rgba(0,0,0,.10) 43% 44%,transparent 45%),linear-gradient(90deg,transparent 49.6%,rgba(60,44,20,.2) 50%,transparent 50.4%);pointer-events:none}
.vu-meter::before{content:'';position:absolute;inset:0;background:var(--vu-cover-tint,transparent);mix-blend-mode:color;opacity:var(--vu-cover-tint-opacity,0);pointer-events:none;z-index:0}.vu-meter>*{z-index:1}.vu-color{position:absolute;left:10px;top:10px;z-index:9;width:34px;height:34px;border-radius:50%;border:1px solid rgba(255,255,255,.30);background:rgba(12,14,17,.78);color:#fff;font-size:.92rem;cursor:pointer;box-shadow:0 3px 12px #0006}.vu-color.on{border-color:var(--player-accent,#ffd86b);box-shadow:0 0 10px rgba(255,255,255,.16),0 3px 12px #0006}.vu-analysis-status[hidden]{display:none!important}.vu-analysis-status{position:absolute;z-index:8;top:13px;left:50%;transform:translateX(-50%);max-width:48%;padding:4px 8px;border-radius:999px;background:rgba(10,12,15,.64);font-size:clamp(.48rem,.8vw,.62rem);font-weight:750;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;opacity:.88}
.vu-label{position:absolute;top:9%;left:0;right:0;text-align:center;color:#332d20;font-family:Georgia,serif;font-weight:900;letter-spacing:.12em;font-size:clamp(.68rem,1.5vw,.96rem)}
.vu-channel{position:absolute;left:7%;bottom:9%;font-size:clamp(.58rem,1.2vw,.76rem);font-weight:900;color:#423927}.vu-channel.r{left:auto;right:7%}
.vu-scale{position:absolute;left:9%;right:9%;bottom:14%;height:48%;border-top:2px solid #574c34;border-radius:50% 50% 0 0}.vu-scale span{position:absolute;bottom:100%;transform-origin:50% 58px;color:#423927;font-size:clamp(.45rem,.9vw,.62rem);font-weight:800}.vu-scale .s1{left:2%}.vu-scale .s2{left:23%}.vu-scale .s3{left:48%}.vu-scale .s4{left:74%}.vu-scale .s5{left:96%;color:#8d1d1d}
.vu-red{position:absolute;right:7%;bottom:14%;width:8%;height:3px;background:#a52b2b;transform:rotate(-10deg);transform-origin:right center;opacity:.85}
.vu-needle{position:absolute;width:2px;height:81%;left:50%;bottom:3%;background:#1e1a14;transform-origin:50% 100%;transform:translateX(-50%) rotate(var(--needle,-57deg));transition:transform .10s linear;box-shadow:0 0 1px #000}.vu-needle::after{content:'';position:absolute;bottom:-6px;left:50%;width:12px;height:12px;border-radius:50%;background:#25211b;transform:translateX(-50%);box-shadow:0 1px 3px #0008}
/* Une aiguille ghost fine, calme et absente tant qu'aucune attaque forte n'est detectee. */
.vu-needle.vu-ghost{width:1px;height:81%;opacity:0;background:var(--player-accent,#a85b3e);box-shadow:none;transition:none;pointer-events:none}
.vu-needle.vu-ghost::after{display:none}
.vu-brand{position:absolute;bottom:5%;left:0;right:0;text-align:center;font-size:clamp(.48rem,.9vw,.62rem);font-weight:850;letter-spacing:.12em;color:#54482f;opacity:.9}
.vu-tech{display:grid;grid-template-columns:repeat(6,minmax(0,1fr));gap:5px;align-items:stretch}.vu-tech-item{background:rgba(14,16,19,.78);border:1px solid rgba(255,255,255,.12);border-radius:9px;padding:6px 5px;min-width:0;text-align:center;box-shadow:inset 0 0 0 1px rgba(0,0,0,.18)}.vu-tech-item .k{font-size:clamp(.42rem,.72vw,.58rem);letter-spacing:.05em;text-transform:uppercase;opacity:.52;white-space:nowrap}.vu-tech-item .v{margin-top:2px;font-size:clamp(.58rem,1vw,.78rem);font-weight:800;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.vu-power{position:absolute;left:10px;top:10px;z-index:9;width:34px;height:34px;border-radius:50%;border:1px solid rgba(255,255,255,.30);background:rgba(12,14,17,.78);color:#fff;font-size:1rem;font-weight:900;cursor:pointer;box-shadow:0 3px 12px #0006;display:flex;align-items:center;justify-content:center}.vu-power.on{color:#ffd86b;border-color:#ffd86b88;box-shadow:0 0 12px #ffd86b33,0 3px 12px #0006}.vu-view.vu-off .vu-meter{filter:brightness(.24) saturate(.35);opacity:.78;background:#2b2b28}.vu-view.vu-off .vu-label,.vu-view.vu-off .vu-scale,.vu-view.vu-off .vu-channel,.vu-view.vu-off .vu-brand,.vu-view.vu-off .vu-red{opacity:.18}.vu-view.vu-off .vu-needle{opacity:.30}.vu-view.vu-off .vu-tech{opacity:.72}
@media(max-width:700px) and (orientation:portrait){body.fp-album-view:not(.force-landscape) .vu-tech{width:min(56vw,300px);margin-left:0;grid-template-columns:repeat(2,minmax(0,1fr));gap:5px}body.fp-album-view:not(.force-landscape) .vu-tech-item{padding:6px 5px}body.fp-album-view:not(.force-landscape) .vu-tech-item .k{font-size:.54rem}body.fp-album-view:not(.force-landscape) .vu-tech-item .v{font-size:.72rem}.vu-tech-item.wide{grid-column:span 2}}
.meta{margin-top:16px}.title{font-size:1.65rem;font-weight:800;line-height:1.1}.sub{opacity:.58;margin-top:4px}.playback-album-title{font-size:clamp(1.45rem,2.25vw,2rem);font-weight:800;line-height:1.12;text-align:center;white-space:normal;overflow-wrap:anywhere;margin:2px auto 0;max-width:100%}
.tech{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:8px;margin-top:14px}.tech span{border:1px solid #34383f;border-radius:999px;padding:6px 9px;font-size:.78rem;white-space:nowrap;text-align:center;display:flex;align-items:center;justify-content:center}
.mode-row{position:relative;display:flex;align-items:center;justify-content:center;margin:0 0 12px}.mode-center{display:flex;align-items:center;justify-content:center;gap:10px}.mode-row .state{display:none}.mode{border:1px solid var(--accent);border-radius:10px;padding:9px 12px;font-size:.76rem;box-sizing:border-box}
.state{margin-left:auto;opacity:.72;font-size:.8rem}.bar{height:18px;background:#3b4047;border:2px solid #7a818c;border-radius:99px;overflow:hidden;margin-top:14px;cursor:pointer;touch-action:manipulation;box-shadow:inset 0 0 0 1px #111}.fill{height:100%;width:0;background:var(--accent);min-width:0}.times{display:flex;justify-content:space-between;color:#f4f4f4;font-size:.78rem;margin-top:6px;font-variant-numeric:tabular-nums}.gapless-prep{display:none;border:2px solid #858b94;border-radius:12px;background:rgba(32,36,42,.98);padding:10px 13px;color:#fff;box-shadow:0 8px 26px #0008;text-align:left;box-sizing:border-box}.gapless-prep.show{display:block;position:relative;left:auto;transform:none;top:-13px;bottom:auto;width:100%;z-index:2;margin:8px 0 0}body.fp-album-view .gapless-prep.show{margin:8px 0 0}.gapless-prep.needed{border-color:#d7a94a}.gapless-prep.preparing,.gapless-prep.background{border-color:#e9c45a}.gapless-prep.ready,.gapless-prep.cached{border-color:#78c78a}.gapless-prep.error{border-color:#e36a6a}.gapless-prep-title{font-weight:800}.gapless-prep-detail{margin-top:3px;font-size:.82rem;color:#f0f0f0}.listen-now{margin-top:9px;border:2px solid #f1f1f1;background:#f1f1f1;color:#111;border-radius:10px;padding:9px 12px;font-weight:800;cursor:pointer}.controls{display:flex;justify-content:center;gap:14px;margin-top:14px;padding-top:4px;padding-bottom:4px}
.c{width:54px;height:54px;border-radius:50%;border:1px solid #484c53;background:#202329;color:#fff;font-size:19px;cursor:pointer;display:grid;place-items:center;padding:0;line-height:1}.c.main{width:64px;height:64px;min-width:64px;min-height:64px;flex:0 0 64px;background:#eee;color:#111;font-size:22px}.c:disabled{opacity:.22}
.side{min-width:0}.album-name{font-size:clamp(2rem,3vw,3rem);font-weight:800;line-height:1}.album-artist{opacity:.58;margin-top:6px}.tabs{display:flex;align-items:center;gap:10px;margin:18px 0 12px}.disc-label{margin-right:auto;font-size:.76rem;letter-spacing:.12em;opacity:.5}.playback-left-actions{margin-right:auto;display:flex;align-items:center;gap:7px}.read-toggle{font-weight:800;transition:background .18s ease,border-color .18s ease,box-shadow .18s ease}.read-toggle.read-ready{background:#1f7a3d;border-color:#2fa85a;color:#fff;box-shadow:0 0 0 1px #2fa85a44}.read-toggle.read-stop{background:#8d2028;border-color:#c43c48;color:#fff;box-shadow:0 0 0 1px #c43c4844}
.seek-spinner{position:absolute;width:22px;height:22px;margin:-11px 0 0 -11px;border:3px solid rgba(255,255,255,.32);border-top-color:#fff;border-radius:50%;animation:fpSeekSpin .72s linear infinite;z-index:8;pointer-events:none;filter:drop-shadow(0 1px 3px #000)}@keyframes fpSeekSpin{to{transform:rotate(360deg)}}.seek-locked{cursor:wait!important}.seek-locked .mini-seekzone{pointer-events:none}.seek-locked#progressbar{pointer-events:none}
body.fp-all-albums-view .album-toolbar{position:sticky;top:8px;z-index:18;background:color-mix(in srgb,var(--nav-bg,#0b0c0e) 90%,transparent);backdrop-filter:blur(10px);padding:8px;border:1px solid #30353b;border-radius:12px;box-shadow:0 8px 24px #0007}.purge-playback{width:38px;height:34px;padding:0;display:inline-flex;align-items:center;justify-content:center}.purge-list-icon{position:relative;width:18px;height:16px;display:block}.purge-list-icon i{position:absolute;left:1px;width:15px;height:2px;border-radius:2px;background:currentColor}.purge-list-icon i:nth-child(1){top:2px}.purge-list-icon i:nth-child(2){top:7px}.purge-list-icon i:nth-child(3){top:12px}.purge-list-icon:after{content:'';position:absolute;left:8px;top:-1px;width:2px;height:19px;background:currentColor;transform:rotate(-42deg);border-radius:2px}.tab{border:1px solid #3b4047;background:#17191d;color:#eee;border-radius:999px;padding:8px 13px;cursor:pointer}.tab.on{border-color:var(--accent);background:var(--accent)}.tab:disabled{opacity:.28;cursor:not-allowed;background:#17191d;border-color:#30343a}.player-settings-wrap{position:relative}.player-gear{width:36px;height:36px;padding:0!important;display:flex;align-items:center;justify-content:center;font-size:1rem}.player-settings-menu{position:absolute;right:0;top:calc(100% + 8px);min-width:260px;background:#14171b;border:1px solid #3b4047;border-radius:12px;padding:8px;box-shadow:0 16px 45px #0009;display:none;z-index:60}.player-settings-menu.show{display:block}.player-settings-menu button{width:100%;text-align:left;background:transparent;color:#eee;border:0;border-radius:8px;padding:10px 11px;cursor:pointer}.player-settings-menu button:hover{background:#22262c}.player-settings-library{padding:9px 11px;border-bottom:1px solid #292d33;margin-bottom:5px;font-size:.82rem;opacity:.72}body.fp-album-view .top-center,body.fp-album-view .top-right{display:none}body.fp-album-view .head{display:grid;grid-template-columns:minmax(350px,500px) 1px minmax(380px,1fr);gap:30px;align-items:start}body.fp-album-view .head-identity{grid-column:1;text-align:center}body.fp-album-view .brand{font-size:clamp(1.78rem,2.85vw,2.62rem);line-height:1.02;text-align:center}body.fp-album-view .version{display:none}body.fp-album-view .head-album{display:block;grid-column:3;text-align:center;font-size:clamp(1.45rem,2.25vw,2.15rem);line-height:1.08;overflow-wrap:anywhere}
.panel{border-top:1px solid var(--line)}.disc{display:flex;align-items:center;justify-content:space-between;gap:14px;padding:16px 8px 7px;font-size:.75rem;letter-spacing:.12em;opacity:.5}.disc-total{font-variant-numeric:tabular-nums;letter-spacing:.04em;white-space:nowrap}.track{display:grid;grid-template-columns:48px 1fr 58px;gap:10px;padding:11px 8px;border-bottom:1px solid #23262b;cursor:pointer;border-radius:8px}.track:hover,.track.current{background:#17191d}.dur,.num{opacity:.5}.dur{text-align:right}
.lyrics{min-height:430px;padding:28px 18px}.lyrics-loading,.lyrics-empty{min-height:360px;display:flex;align-items:center;justify-content:center;text-align:center;opacity:.5}.lyrics-text{white-space:pre-wrap;text-align:center;line-height:1.72;font-size:1rem;max-width:760px;margin:0 auto;padding:6px 8px 40px}.lyrics-source{text-align:center;opacity:.35;font-size:.72rem;margin-bottom:18px}.bottom-nav{display:none!important}.navbtn{padding:10px 15px;border:1px solid #3b4047;background:#17191d;color:#eee;border-radius:999px;cursor:pointer}.navbtn.on{background:var(--accent);border-color:var(--accent)}.navbtn.disabled{opacity:.35}
.settings-wrap{position:relative}.settings-menu{position:absolute;right:0;top:calc(100% + 8px);min-width:245px;background:#14171b;border:1px solid #3b4047;border-radius:12px;padding:8px;box-shadow:0 16px 45px #0009;display:none;z-index:40}.settings-menu.show{display:block}.settings-menu button{width:100%;text-align:left;background:transparent;color:#eee;border:0;border-radius:8px;padding:10px 11px;cursor:pointer}.settings-menu button:hover{background:#22262c}.settings-title{font-size:.72rem;opacity:.45;padding:5px 11px 6px;text-transform:uppercase;letter-spacing:.08em}.settings-library{padding:8px 11px 10px;font-size:.86rem;opacity:.72;border-bottom:1px solid #292d33;margin-bottom:5px}.header-gear{width:40px;height:40px;padding:0!important;display:grid;place-items:center;font-size:1.12rem}.appearance-wrap{position:relative}.appearance-menu{position:absolute;right:0;top:calc(100% + 8px);min-width:220px;background:#14171b;border:1px solid #3b4047;border-radius:12px;padding:8px;box-shadow:0 16px 45px #0009;display:none;z-index:40}.appearance-menu.show{display:block}.appearance-menu button{width:100%;text-align:left;background:transparent;color:#eee;border:0;border-radius:8px;padding:10px 11px;cursor:pointer}.appearance-menu button:hover{background:#22262c}.appearance-note{font-size:.72rem;opacity:.4;padding:5px 11px 7px}
.miniplayer{position:fixed;left:50%;transform:translateX(-50%);bottom:12px;width:min(calc(100% - 44px),1456px);height:78px;background:rgba(18,20,23,.97);backdrop-filter:blur(12px);border:1px solid #353a42;border-radius:14px;display:none;align-items:center;padding:7px 12px;z-index:25;box-shadow:0 10px 35px #0008;cursor:pointer;overflow:hidden}.miniplayer.show{display:block}.mini-progress{position:absolute;left:0;top:0;bottom:0;width:0;background:color-mix(in srgb,var(--accent) 28%,transparent);pointer-events:none;transition:width .35s linear;z-index:0}.mini-seekzone{position:absolute;left:0;right:0;bottom:0;height:12px;z-index:3;cursor:ew-resize;background:transparent}.mini-seekzone:hover{background:rgba(255,255,255,.05)}.miniplayer>div:not(.mini-progress){z-index:1}.mini-times-right{position:absolute;right:16px;top:50%;transform:translateY(-50%);min-width:190px;text-align:right;font-size:.95rem;font-weight:700;font-variant-numeric:tabular-nums;opacity:.96;pointer-events:none;text-shadow:0 1px 2px #000;white-space:nowrap;line-height:1.15}.mini-time-total{font-size:1.02em}.mini-time-detail{margin-top:4px;font-size:.86em;opacity:.88}.mini-time-sep{opacity:.62}.minileft{position:absolute;left:72px;top:50%;transform:translateY(-50%);width:calc(50% - 240px);display:flex;align-items:center;gap:11px;min-width:0}.miniart{width:60px;height:60px;border-radius:8px;object-fit:cover;background:#202329;flex:0 0 auto}.minitext{min-width:0}.minititle{font-weight:700;line-height:1.18;display:-webkit-box;-webkit-box-orient:vertical;-webkit-line-clamp:2;overflow:hidden}.minisub{display:none}.minicontrols{position:absolute;left:50%;top:50%;transform:translate(-50%,-50%);display:flex;align-items:center;justify-content:center;gap:7px}.minibtn{width:44px;height:44px;border-radius:50%;border:1px solid #474c54;background:#202329;color:#fff;cursor:pointer}.minibtn.main{background:#eee;color:#111}.toast{position:fixed;left:50%;bottom:92px;transform:translateX(-50%);background:#272a30;border:1px solid #454a53;padding:10px 14px;border-radius:10px;opacity:0;pointer-events:none;transition:.18s;z-index:50}.toast.show{opacity:1}
/* Beta4 — couleurs Navigation / Lecture indépendantes */
body:not(.fp-album-view) .select,body:not(.fp-album-view) .btn,body:not(.fp-album-view) .artist-row:hover,body:not(.fp-album-view) .track:hover,body:not(.fp-album-view) .track.current{background:var(--nav-panel)}
body:not(.fp-album-view) .btn.on{border-color:var(--nav-accent);box-shadow:inset 0 0 0 1px var(--nav-accent)}
body.fp-album-view .tab,body.fp-album-view .track:hover,body.fp-album-view .track.current{background:var(--player-panel)}body.fp-album-view #sidepanel{background:color-mix(in srgb,var(--player-panel) 92%,transparent);border-color:color-mix(in srgb,var(--player-panel) 68%,white);border-radius:12px;transition:background .35s ease,border-color .35s ease}
body.fp-album-view .tab.on{background:var(--player-accent);border-color:var(--player-accent)}
body.fp-album-view .fill{background:var(--player-accent)}
/* 056 revue : correction du centre geometrie du bandeau, sans changer les actions */
.minicontrols{left:calc(50% + var(--mini-shift,25.5px));}
.minibtn{display:inline-flex!important;align-items:center!important;justify-content:center!important;padding:0!important;line-height:0!important;text-align:center!important;box-sizing:border-box!important;flex:none;position:relative}
.minibtn svg.transport-icon{position:absolute!important;top:50%!important;left:50%!important;transform:translate(-50%,-50%)!important;margin:0!important;display:block!important;width:24px!important;height:24px!important;pointer-events:none}
@media(max-width:820px){.minicontrols{--mini-shift:23.5px}}
@media(max-width:520px){.minicontrols{--mini-shift:18px}.minibtn svg.transport-icon{width:21px!important;height:21px!important}}
.mini-times-right{text-align:center!important}
.mini-time-total,.mini-time-detail{text-align:center!important}
.miniplayer{background:color-mix(in srgb,var(--adaptive-mini-panel) 97%,transparent)!important;transition:background .35s ease,border-color .35s ease}
.mini-progress{background:color-mix(in srgb,var(--adaptive-mini-accent) 28%,transparent)!important;transition:background .35s ease,width .35s linear}
@media(max-width:820px){.wrap{padding:12px 14px 82px}.head{padding-top:44px}.top-center{top:0}.top-right{max-width:62%;justify-content:flex-end}.select{max-width:170px}.miniplayer{width:calc(100% - 28px);height:72px;bottom:8px}.miniart{width:54px;height:54px}.minileft{left:12px;width:calc(50% - 120px)}.mini-times-right{right:10px;min-width:168px;font-size:.82rem}.minibtn{width:40px;height:40px}.minititle{font-size:.88rem}.minisub{font-size:.72rem}}
@media(max-width:520px){.minicontrols{gap:3px}.brand{font-size:1.15rem}.version{font-size:.66rem}.top-right{max-width:100%;gap:5px}.select,.btn{padding:7px 9px;font-size:.76rem}.top-center .navbtn{padding:7px 10px;font-size:.78rem}.grid{grid-template-columns:repeat(2,minmax(0,1fr));gap:12px}body.force-portrait .grid{grid-template-columns:repeat(3,minmax(0,1fr));gap:8px}body.force-portrait .ct{font-size:.76rem;line-height:1.15}.miniplayer{padding:6px 8px}.minileft{left:8px;width:calc(50% - 90px)}.mini-times-right{right:6px;min-width:138px;font-size:.68rem}.minicontrols{gap:4px}.minibtn{width:32px;height:32px}}
body.force-portrait.fp-album-view .head{grid-template-columns:1fr;display:grid}body.force-portrait.fp-album-view .head-identity{grid-column:1}body.force-portrait .wrap{max-width:760px}body.force-portrait .grid{grid-template-columns:repeat(3,minmax(0,1fr));gap:12px}body.force-portrait .head{padding-top:44px}body.force-portrait .top-center{top:0}body.force-portrait .player-layout{grid-template-columns:1fr;min-height:auto}body.force-portrait .divider{display:none}body.force-portrait .cover-shell{width:42%;max-width:250px;float:left;margin-right:18px;overflow:visible}body.force-portrait .cover{width:100%;max-width:none;float:none;margin:0}body.force-portrait .left{display:block}body.force-portrait .tech{grid-template-columns:1fr 1fr}body.force-portrait .controls{margin-top:18px;padding-bottom:8px}body.force-portrait .side{margin-top:18px}
body.force-landscape .wrap{max-width:1500px}body.force-landscape .grid{grid-template-columns:repeat(auto-fill,minmax(150px,1fr))}
body.force-landscape.fp-album-view{height:100dvh;overflow:hidden}
body.force-landscape.fp-album-view .wrap{height:100dvh;overflow:hidden}
body.force-landscape.fp-album-view .cover{touch-action:none;-webkit-user-drag:none;user-select:none}
/* 4.8.9 — paysage : statique / fonctionnel / dynamique */
body.force-landscape.fp-album-view .head{grid-template-columns:minmax(300px,430px) 1px minmax(380px,1fr)}
body.force-landscape .player-layout{grid-template-columns:minmax(300px,430px) 1px minmax(380px,1fr);height:calc(100dvh - 150px);min-height:0;max-height:calc(100dvh - 150px);align-items:stretch;overflow:hidden}
body.force-landscape .left{height:100%;min-height:0;display:flex;flex-direction:column;overflow-y:hidden;overflow-x:visible}
body.force-landscape .cover-shell{width:calc(100% - 10px);max-width:calc(100% - 10px);height:auto;max-height:calc(100dvh - 300px);min-height:120px;aspect-ratio:1;align-self:center;flex:1 1 auto;overflow:visible}body.force-landscape .cover{width:100%;height:100%;max-width:none;max-height:none;min-height:0;object-fit:contain}
body.force-landscape .meta{margin-top:12px;flex:0 0 auto}
body.force-landscape .title{font-size:clamp(1.05rem,1.55vw,1.30rem);line-height:1.08}
body.force-landscape .side .album-name{font-size:clamp(1.25rem,1.8vw,1.60rem);line-height:1.08}
body.force-landscape .side .album-artist{margin-top:4px;font-size:.88rem}
body.force-landscape .controls{margin-top:10px;padding-bottom:0;flex:0 0 auto}
body.force-landscape .side{height:100%;min-height:0;display:flex;flex-direction:column;overflow:hidden}
body.force-landscape .side .album-name,body.force-landscape .side .album-artist,body.force-landscape .tabs{flex:0 0 auto}
body.force-landscape .tabs{margin:10px 0 8px}
body.force-landscape #sidepanel{flex:1 1 auto;min-height:0;overflow-y:auto;overscroll-behavior:contain;padding-right:4px;padding-bottom:104px;scroll-padding-bottom:104px;scrollbar-gutter:stable}
body.force-landscape .lyrics{min-height:0}
body.fp-album-view:not(.force-landscape) #sidepanel{padding-bottom:104px;scroll-padding-bottom:104px}

@media(max-width:820px){body.fp-album-view .head{grid-template-columns:1fr;display:grid}body.fp-album-view .head-identity{grid-column:1}.wrap{padding:14px}.grid{grid-template-columns:repeat(2,1fr);gap:14px}.player-layout{grid-template-columns:1fr;min-height:auto}.divider{display:none}.cover-shell{width:42%;max-width:240px;float:left;margin-right:16px;overflow:visible}.cover{width:100%;max-width:none;float:none;margin:0}.left{display:block}.tech{grid-template-columns:1fr 1fr}.controls{margin-top:18px;padding-bottom:8px}.side{margin-top:18px}.album-name{font-size:2rem}.track{grid-template-columns:42px 1fr 54px}.fp-track{grid-template-columns:14px 34px minmax(0,1fr) 50px 36px !important}}


/* 14c — portrait : en-tête compact sur une seule ligne */
body.force-portrait:not(.fp-album-view) .head{display:grid;grid-template-columns:minmax(0,1fr) auto minmax(0,1fr);align-items:start;column-gap:10px;padding-top:0}
body.force-portrait:not(.fp-album-view) .head-identity{grid-column:1;min-width:0;justify-self:start}
body.force-portrait:not(.fp-album-view) .top-center{position:static;left:auto;transform:none;grid-column:2;align-self:start;justify-self:center}
body.force-portrait:not(.fp-album-view) .top-right{grid-column:3;align-self:start;justify-self:end;max-width:none;justify-content:flex-end}
/* 14u — en-tête compact : FredPlayer + navigation + Réglages sur la même ligne */
body.force-portrait.fp-generic-header .head-identity,
body:not(.force-landscape).fp-generic-header .head-identity{
  display:block;
  grid-column:1;
  justify-self:start;
  align-self:center;
}
body.force-portrait.fp-generic-header .version,
body.force-portrait.fp-generic-header .crumb,
body:not(.force-landscape).fp-generic-header .version,
body:not(.force-landscape).fp-generic-header .crumb{display:none}
body.force-portrait.fp-generic-header .head,
body:not(.force-landscape).fp-generic-header .head{
  grid-template-columns:auto minmax(0,1fr) auto;
  align-items:center;
}
body.force-portrait.fp-generic-header .top-center,
body:not(.force-landscape).fp-generic-header .top-center{
  grid-column:2;
  justify-self:center;
  align-self:center;
}
body.force-portrait.fp-generic-header .top-right,
body:not(.force-landscape).fp-generic-header .top-right{
  grid-column:3;
  justify-self:end;
  align-self:center;
}
/* 14z2 — portrait : mur/liste pour la vue globale Albums */
body.album-portrait-list .album-list{display:flex;flex-direction:column;gap:8px;margin-top:8px}
body.album-portrait-list .album-list-row{display:grid;grid-template-columns:72px minmax(0,1fr);gap:12px;align-items:center;padding:7px 4px;border-bottom:1px solid #25282d;cursor:pointer}
body.album-portrait-list .album-list-thumb{width:72px;height:72px;object-fit:cover;border-radius:8px;background:#17191d}
body.album-portrait-list .album-list-text{min-width:0}
body.album-portrait-list .album-list-title{font-size:.96rem;font-weight:650;line-height:1.2;overflow:hidden;text-overflow:ellipsis}
body.album-portrait-list .album-list-artist{margin-top:5px;color:#9da3ad;font-size:.80rem;line-height:1.15;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
@media(min-width:700px){body.album-portrait-list .album-list-row{grid-template-columns:86px minmax(0,1fr)}body.album-portrait-list .album-list-thumb{width:86px;height:86px}}

/* 14f — portrait artistes / mode Mur : densité renforcée, sans toucher au header */
body.force-portrait.artist-portrait-wall .grid{grid-template-columns:repeat(4,minmax(0,1fr));gap:8px}
body.force-portrait.artist-portrait-wall .ct{font-size:.72rem;line-height:1.12;margin-top:5px}
@media(min-width:700px){body.force-portrait.artist-portrait-wall .grid{grid-template-columns:repeat(5,minmax(0,1fr));gap:10px}body.force-portrait.artist-portrait-wall .ct{font-size:.80rem}}

@media (orientation:portrait){
  body:not(.force-landscape):not(.fp-album-view) .head{display:grid;grid-template-columns:minmax(0,1fr) auto minmax(0,1fr);align-items:start;column-gap:10px;padding-top:0}
  body:not(.force-landscape):not(.fp-album-view) .head-identity{grid-column:1;min-width:0;justify-self:start}
  body:not(.force-landscape):not(.fp-album-view) .top-center{position:static;left:auto;transform:none;grid-column:2;align-self:start;justify-self:center}
  body:not(.force-landscape):not(.fp-album-view) .top-right{grid-column:3;align-self:start;justify-self:end;max-width:none;justify-content:flex-end}
}


/* 14e — portrait étroit : préserver FredPlayer sans chevauchement */
@media(max-width:520px){
  body.force-portrait:not(.fp-album-view) .head,
  body:not(.force-landscape):not(.fp-album-view) .head{
    grid-template-columns:auto minmax(0,1fr) auto;
    column-gap:6px;
  }
  body.force-portrait:not(.fp-album-view) .brand,
  body:not(.force-landscape):not(.fp-album-view) .brand{font-size:.98rem;white-space:nowrap}
  body.force-portrait:not(.fp-album-view) .top-center,
  body:not(.force-landscape):not(.fp-album-view) .top-center{gap:2px;min-width:0}
  body.force-portrait:not(.fp-album-view) .top-center .navbtn,
  body:not(.force-landscape):not(.fp-album-view) .top-center .navbtn{padding:6px 7px;font-size:.68rem}
  body.force-portrait:not(.fp-album-view) .artist-view-toggle,
  body:not(.force-landscape):not(.fp-album-view) .artist-view-toggle{width:30px;height:30px;padding:0!important}
  body.force-portrait:not(.fp-album-view) .header-gear,
  body:not(.force-landscape):not(.fp-album-view) .header-gear{width:34px;height:34px;font-size:1rem}
}


/* 14j — vue Albums sur petit écran portrait : le nom de l’artiste passe réellement sous les commandes.
   Breakpoint élargi pour couvrir les smartphones dont le viewport CSS dépasse 520 px. */
@media(max-width:700px){
  body.force-portrait.fp-artist-albums-view .head,
  body:not(.force-landscape).fp-artist-albums-view .head{
    display:grid;
    grid-template-columns:minmax(0,1fr) auto minmax(0,1fr);
    grid-template-rows:auto auto;
    column-gap:6px;
    row-gap:8px;
    align-items:start;
    padding-top:0;
  }
  body.force-portrait.fp-artist-albums-view .head-identity,
  body:not(.force-landscape).fp-artist-albums-view .head-identity{
    grid-column:1 / -1;
    grid-row:2;
    justify-self:center;
    text-align:center;
    min-width:0;
    max-width:100%;
  }
  body.force-portrait.fp-artist-albums-view .brand,
  body:not(.force-landscape).fp-artist-albums-view .brand{
    white-space:normal;
    overflow-wrap:anywhere;
    text-align:center;
    line-height:1.08;
  }
  body.force-portrait.fp-artist-albums-view .crumb,
  body:not(.force-landscape).fp-artist-albums-view .crumb{display:none}
  body.force-portrait.fp-artist-albums-view .top-center,
  body:not(.force-landscape).fp-artist-albums-view .top-center{
    grid-column:2;
    grid-row:1;
    position:static;
    left:auto;
    transform:none;
    justify-self:center;
  }
  body.force-portrait.fp-artist-albums-view .top-right,
  body:not(.force-landscape).fp-artist-albums-view .top-right{
    grid-column:3;
    grid-row:1;
    justify-self:end;
  }
}

/* Playlist state — active interface only */
.fp-track{
  display:grid !important;
  grid-template-columns:18px 42px minmax(0,1fr) 58px 38px !important;
  gap:8px !important;
  align-items:center !important;
  min-height:46px;
  padding:10px 8px !important;
  opacity:1;
  transition:background .16s ease,opacity .16s ease;
}
.fp-track.fp-past{opacity:.42}
.fp-track.fp-past:hover{opacity:.72}
.fp-track.fp-current{
  background:rgba(255,255,255,.055) !important;
  opacity:1 !important;
}
.fp-track-title{
  min-width:0;
  overflow:hidden;
  text-overflow:ellipsis;
  white-space:nowrap;
  font-weight:560;
}
.fp-track.fp-current .fp-track-title{font-weight:650}
.fp-eq{
  width:14px;
  height:14px;
  display:flex;
  align-items:flex-end;
  justify-content:center;
  gap:2px;
  opacity:0;
}
.fp-current .fp-eq{opacity:.8}
.fp-eq span{
  display:block;
  width:2px;
  height:10px;
  border-radius:2px;
  background:var(--accent);
  transform-origin:bottom;
  animation:fpEqPulse .72s ease-in-out infinite;
}
.fp-eq span:nth-child(1){animation-delay:-.48s}
.fp-eq span:nth-child(2){animation-delay:-.24s}
.fp-eq span:nth-child(3){animation-delay:0s}
.fp-paused .fp-eq span{animation-play-state:paused}
@keyframes fpEqPulse{
  0%,100%{transform:scaleY(.28)}
  50%{transform:scaleY(1)}
}

/* 14y — correctifs appliqués au vrai HTML_NAV */

/* Vue Albums : navigation à gauche, tri à droite avant Réglages. */
body.fp-artist-albums-view .head{
  display:grid;
  grid-template-columns:minmax(0,1fr) auto;
  grid-template-rows:auto auto;
  column-gap:8px;
  row-gap:7px;
  align-items:center;
}
body.fp-artist-albums-view .top-center{
  position:static !important;
  left:auto !important;
  transform:none !important;
  grid-column:1 !important;
  grid-row:1 !important;
  justify-self:start !important;
}
body.fp-artist-albums-view .top-right{
  grid-column:2 !important;
  grid-row:1 !important;
  justify-self:end !important;
}
body.fp-artist-albums-view .head-identity{
  grid-column:1 / -1 !important;
  grid-row:2 !important;
  justify-self:center !important;
  text-align:center !important;
  max-width:92%;
}
body.fp-artist-albums-view .brand{
  font-size:clamp(1rem,2vw,1.28rem) !important;
  line-height:1.1;
  white-space:normal !important;
  overflow-wrap:anywhere;
}
body.fp-artist-albums-view .version,
body.fp-artist-albums-view .crumb{display:none !important}

/* Albums : même densité que le mur Artistes. */
body.fp-artist-albums-view .album-grid{
  grid-template-columns:repeat(4,minmax(0,1fr)) !important;
  gap:8px !important;
}
body.fp-artist-albums-view .album-grid .ct{
  font-size:.72rem !important;
  line-height:1.12;
  margin-top:5px;
}
@media(min-width:700px){
  body.fp-artist-albums-view .album-grid{
    grid-template-columns:repeat(5,minmax(0,1fr)) !important;
    gap:10px !important;
  }
  body.fp-artist-albums-view .album-grid .ct{font-size:.80rem !important}
}

/* Vue Lecture : pochette centrée. */
body.fp-album-view .cover-shell{
  float:none !important;
  margin-left:auto !important;
  margin-right:auto !important;
}
@media(max-width:900px){
  body.fp-album-view .cover-shell{
    width:min(58vw,320px) !important;
    max-width:320px !important;
  }
}

/* Playlist / Paroles : scroll indépendant afin de garder la pochette visible. */
body.fp-album-view #sidepanel{
  overflow-y:auto !important;
  overscroll-behavior:contain;
  scrollbar-gutter:stable;
  min-height:0;
}
@media(max-width:900px){
  body.fp-album-view #sidepanel{max-height:42dvh !important}
}
body.fp-album-view .side{min-height:0}

/* Au scroll vers le bas, ce qui est au-dessus de la pochette se replie. */
body.fp-album-view .head,
body.fp-album-view .mode-row{
  transition:opacity .18s ease,max-height .22s ease,margin .22s ease,padding .22s ease;
}
body.fp-album-view.player-scroll-compact .head,
body.fp-album-view.player-scroll-compact .mode-row{
  opacity:1 !important;
  max-height:none !important;
  overflow:visible !important;
  margin-bottom:12px !important;
  padding-top:0 !important;
  padding-bottom:0 !important;
  pointer-events:auto;
}

/* 14z — mur global Albums : 4 colonnes sur écran étroit, 5 dès 700 px. */
body.fp-all-albums-view .all-album-grid{
  grid-template-columns:repeat(4,minmax(0,1fr)) !important;
  gap:8px !important;
}
body.fp-all-albums-view .all-album-grid .ct{
  font-size:.72rem !important;
  line-height:1.12;
  margin-top:5px;
}
body.fp-all-albums-view .all-album-grid .cs{font-size:.68rem !important}
@media(min-width:700px){
  body.fp-all-albums-view .all-album-grid{
    grid-template-columns:repeat(5,minmax(0,1fr)) !important;
    gap:10px !important;
  }
  body.fp-all-albums-view .all-album-grid .ct{font-size:.80rem !important}
  body.fp-all-albums-view .all-album-grid .cs{font-size:.72rem !important}
}

/* 14z3 — cohérence paysage : 7 colonnes sur les murs Artistes/Albums.
   Le bouton Mur/Liste des Albums reste disponible en paysage. */
body.force-landscape.artist-portrait-wall .grid,
body.force-landscape.fp-all-albums-view .all-album-grid,
body.force-landscape.fp-artist-albums-view .album-grid{
  grid-template-columns:repeat(7,minmax(0,1fr)) !important;
  gap:10px !important;
}
@media (orientation: landscape){
  body:not(.force-portrait).artist-portrait-wall .grid,
  body:not(.force-portrait).fp-all-albums-view .all-album-grid,
  body:not(.force-portrait).fp-artist-albums-view .album-grid{
    grid-template-columns:repeat(7,minmax(0,1fr)) !important;
    gap:10px !important;
  }
}

/* 14z1 — Playlist / Paroles : bloc réellement borné à la fenêtre.
   Il doit pouvoir défiler sans déplacer la pochette. */
body.fp-album-view .side{
  display:flex;
  flex-direction:column;
  min-height:0 !important;
}
body.fp-album-view #sidepanel{
  flex:0 0 auto;
  height:clamp(260px,52dvh,620px);
  min-height:0;
  max-height:none !important;
  overflow-y:auto !important;
  overflow-x:hidden;
  overscroll-behavior:contain;
  scrollbar-gutter:stable;
  touch-action:pan-y;
  cursor:grab;
  user-select:none;
  -webkit-user-select:none;
}
body.fp-album-view #sidepanel.fp-dragging{cursor:grabbing}
body.fp-album-view #sidepanel .lyrics-text{user-select:text;-webkit-user-select:text}
body.fp-album-view.player-scroll-compact #sidepanel{height:clamp(300px,62dvh,720px)}

/* En paysage, la colonne droite occupe déjà une hauteur fixe : le panneau
   prend simplement toute la place restante. */
body.force-landscape.fp-album-view #sidepanel{
  flex:1 1 auto;
  height:auto;
  max-height:none !important;
}
@media(max-width:900px){
  body.fp-album-view:not(.force-landscape) #sidepanel{height:clamp(250px,44dvh,520px)}
  body.fp-album-view.player-scroll-compact:not(.force-landscape) #sidepanel{height:clamp(300px,56dvh,620px)}
}

/* APK-1 — Lecture en portrait étroit : aucune commande ne sort de l'écran.
   La ligne CD reste lisible et les six actions occupent deux rangées égales. */
@media(max-width:620px) and (orientation:portrait){
  body.fp-album-view:not(.force-landscape) .tabs{
    display:grid;
    grid-template-columns:repeat(3,minmax(0,1fr));
    gap:7px;
    width:100%;
    margin:14px 0 10px;
  }
  body.fp-album-view:not(.force-landscape) .disc-label{
    grid-column:1 / -1;
    margin:0 0 1px;
    min-width:0;
  }
  body.fp-album-view:not(.force-landscape) .tabs>.tab,
  body.fp-album-view:not(.force-landscape) .tabs>.player-settings-wrap{
    width:100%;
    min-width:0;
  }
  body.fp-album-view:not(.force-landscape) .tabs>.tab{
    padding:8px 5px;
    overflow:hidden;
    text-overflow:ellipsis;
    white-space:nowrap;
  }
  body.fp-album-view:not(.force-landscape) .player-gear{
    width:100%;
    min-width:0;
  }
}

/* Beta5.10 — Vue Lecture en paysage AUTO : retrouver une playlist haute.
   En mode Auto, aucune classe force-landscape n'est posée sur <body> ; les
   règles portrait/écran étroit pouvaient donc réduire le panneau à ~8 pistes.
   En paysage réel, on réserve de nouveau environ 68 % de la hauteur visible,
   sans modifier le comportement portrait ni le mode paysage forcé. */
@media (orientation: landscape){
  body:not(.force-portrait).fp-album-view:not(.force-landscape) #sidepanel{
    height:clamp(360px,68dvh,760px) !important;
    max-height:none !important;
  }
}

/* 14z1 — le scroll masque UNIQUEMENT le bandeau Artiste / Album.
   La pochette et la ligne Normal/Gapless restent en place. */
body.fp-album-view .head{
  max-height:180px;
  overflow:hidden;
  transition:opacity .16s ease,max-height .20s ease,margin .20s ease;
}
body.fp-album-view.player-scroll-compact .head{
  opacity:0 !important;
  max-height:0 !important;
  overflow:hidden !important;
  margin-top:0 !important;
  margin-bottom:0 !important;
  pointer-events:none;
}
/* Neutralise l'ancien essai : Normal/Gapless ne doit jamais disparaître. */
body.fp-album-view.player-scroll-compact .mode-row{
  opacity:1 !important;
  max-height:none !important;
  overflow:visible !important;
  margin-bottom:12px !important;
  pointer-events:auto !important;
}


/* Beta5.2e — accès direct à Lecture quand un artiste n'a qu'un album */
.filter-state-capsule{display:none;align-items:center;justify-content:center;width:40px;height:32px;margin-left:22px;padding:0!important;border:1px solid #3b4047;border-radius:999px;background:#1a1d22;color:#d9dde3;cursor:pointer;box-shadow:inset 0 0 0 1px rgba(255,255,255,.02);transition:background .18s,border-color .18s,transform .18s;flex:0 0 40px}
.filter-state-capsule.show{display:inline-flex}
.filter-state-capsule:hover{background:#22262c;border-color:#505761;transform:translateY(-1px)}
.filter-state-capsule .funnel-svg{display:block;width:19px;height:19px;overflow:visible}
.filter-state-capsule.off .filter-slash{display:none}
.lyrics-track-title{display:block!important;text-align:center!important;font-weight:800!important;font-size:1.18rem!important;line-height:1.28;margin:0 auto 16px!important;max-width:760px;padding:0 8px}
.lyrics-track-title+.lyrics-source{margin-top:-2px}

/* APK_04 — portrait smartphone finalisation : disposition compacte et sans doublons. */
.scan-counter{margin-top:10px;font-size:.95rem;font-weight:800;opacity:.9;font-variant-numeric:tabular-nums}
.fp-library-wait.fp-first-scan{min-height:42vh;flex-direction:column;gap:15px;opacity:1!important;padding:28px 18px}.fp-first-scan .spin{width:34px;height:34px;border-width:3px}.fp-first-scan .scan-title{font-size:1.28rem;font-weight:850;line-height:1.18}.fp-first-scan .scan-sub{margin-top:7px;font-size:.96rem;line-height:1.4;opacity:.72}.fp-first-scan .scan-panel{max-width:430px;padding:18px 20px;border:1px solid #343940;border-radius:18px;background:rgba(23,25,29,.72)}
@media(max-width:900px) and (orientation:portrait){
  body.fp-album-view:not(.force-landscape) .wrap{padding-top:4px !important}
  body.fp-album-view:not(.force-landscape) .head{
    display:grid !important;grid-template-columns:1fr !important;gap:2px !important;
    max-height:none !important;margin-bottom:5px !important;padding-top:0 !important
  }
  body.fp-album-view:not(.force-landscape) .head-identity{grid-column:1 !important;text-align:left !important;min-width:0}
  body.fp-album-view:not(.force-landscape) .brand{
    font-size:1.08rem !important;line-height:1.08 !important;text-align:left !important;
    display:-webkit-box;-webkit-box-orient:vertical;-webkit-line-clamp:2;overflow:hidden
  }
  body.fp-album-view:not(.force-landscape) .head-album{
    display:-webkit-box !important;grid-column:1 !important;text-align:left !important;
    font-size:.88rem !important;line-height:1.12 !important;font-weight:650 !important;opacity:.76;
    -webkit-box-orient:vertical;-webkit-line-clamp:2;overflow:hidden;overflow-wrap:anywhere
  }
  body.fp-album-view:not(.force-landscape) .player-layout{display:block !important}
  body.fp-album-view:not(.force-landscape) .left{display:flex !important;flex-direction:column !important;min-width:0}
  body.fp-album-view:not(.force-landscape) .mode-row{
    width:min(58vw,300px) !important;max-width:300px !important;
    justify-content:center !important;margin:0 0 6px 0 !important
  }
  body.fp-album-view:not(.force-landscape) .cover-nav-row{
    display:flex !important;align-items:flex-start !important;justify-content:flex-start !important;
    gap:12px !important;width:100% !important;clear:both !important
  }
  body.fp-album-view:not(.force-landscape) .cover-nav-row .cover-shell{
    float:none !important;align-self:flex-start !important;
    width:min(58vw,300px) !important;max-width:300px !important;
    margin:0 !important;flex:0 1 min(58vw,300px) !important
  }
  body.fp-album-view:not(.force-landscape) .mobile-player-nav{
    display:flex !important;flex:1 1 auto !important;min-width:88px !important;max-width:150px !important;
    flex-direction:column !important;gap:7px !important;padding:0 !important;margin:0 !important
  }
  body.fp-album-view:not(.force-landscape) .mobile-player-nav .tab{
    display:flex !important;align-items:center !important;justify-content:center !important;
    width:100% !important;min-width:0 !important;min-height:38px !important;
    padding:6px 5px !important;border-radius:10px !important;text-align:center !important
  }
  body.fp-album-view:not(.force-landscape) .mobile-player-nav .mobile-gear{font-size:1.08rem !important}
  body.fp-album-view:not(.force-landscape) .side{margin-top:6px !important}
  body.fp-album-view:not(.force-landscape) .tabs{
    display:flex !important;grid-template-columns:none !important;align-items:center !important;justify-content:center !important;
    gap:10px !important;width:100% !important;margin:6px 0 7px !important
  }
  body.fp-album-view:not(.force-landscape) .tabs .disc-label,
  body.fp-album-view:not(.force-landscape) .tabs .desktop-player-nav{display:none !important}
  body.fp-album-view:not(.force-landscape) .tabs .content-tab{
    display:inline-flex !important;width:auto !important;min-width:102px !important;
    padding:7px 15px !important;justify-content:center !important
  }
}


/* APK_05 — finitions portrait et barre Albums artiste. */
body.fp-artist-albums-view .head{
  grid-template-columns:minmax(0,1fr) auto minmax(0,1fr) !important;
  grid-template-rows:auto auto !important;
}
body.fp-artist-albums-view .top-center{
  grid-column:2 !important;
  grid-row:1 !important;
  justify-self:center !important;
  display:flex !important;
  align-items:center !important;
  justify-content:center !important;
  flex-wrap:nowrap !important;
  gap:6px !important;
}
body.fp-artist-albums-view .top-right{
  grid-column:3 !important;
  grid-row:1 !important;
  justify-self:end !important;
}
body.fp-artist-albums-view .album-sort-top{
  padding:7px 10px !important;
  font-size:.78rem !important;
  white-space:nowrap !important;
}
@media(max-width:700px) and (orientation:portrait){
  body.fp-album-view:not(.force-landscape) .cover-nav-row{
    align-items:stretch !important;
    justify-content:flex-start !important;
  }
  body.fp-album-view:not(.force-landscape) .cover-nav-row .cover-shell{
    flex:0 0 min(56vw,300px) !important;
  }
  body.fp-album-view:not(.force-landscape) .mobile-player-nav{
    flex:1 1 0 !important;
    align-self:stretch !important;
    justify-content:center !important;
    align-items:center !important;
    padding:0 !important;
  }
  body.fp-album-view:not(.force-landscape) .mobile-player-nav .tab{
    width:min(100%,126px) !important;
    min-width:104px !important;
  }
  body.fp-album-view:not(.force-landscape) .head{
    display:grid !important;
    grid-template-columns:1fr !important;
    gap:2px !important;
    text-align:center !important;
  }
  body.fp-album-view:not(.force-landscape) .head-identity,
  body.fp-album-view:not(.force-landscape) .head-album{
    grid-column:1 !important;
    width:100% !important;
    max-width:100% !important;
    min-width:0 !important;
    text-align:center !important;
  }
  body.fp-album-view:not(.force-landscape) .brand,
  body.fp-album-view:not(.force-landscape) .head-album{
    white-space:nowrap !important;
    overflow:hidden !important;
    text-overflow:ellipsis !important;
    overflow-wrap:normal !important;
  }
  body.fp-album-view:not(.force-landscape) .brand{
    font-size:clamp(.98rem,4vw,1.18rem) !important;
    line-height:1.08 !important;
  }
  body.fp-album-view:not(.force-landscape) .head-album{
    font-size:clamp(.78rem,3.2vw,.96rem) !important;
    line-height:1.08 !important;
  }
  body.fp-artist-albums-view .head{
    grid-template-columns:1fr auto 1fr !important;
  }
  body.fp-artist-albums-view .top-center{
    gap:4px !important;
  }
  body.fp-artist-albums-view .top-center .navbtn,
  body.fp-artist-albums-view .album-sort-top{
    padding:6px 7px !important;
    font-size:.68rem !important;
  }
}


/* APK_06 — lecture portrait : navigation en haut, commandes à droite de la pochette. */
.mobile-player-topnav,.mobile-cover-controls{display:none}
@media(max-width:700px) and (orientation:portrait){
  body.fp-album-view:not(.force-landscape) .top-center,
  body.fp-album-view:not(.force-landscape) .top-right{display:none !important}
  body.fp-album-view:not(.force-landscape) .head{margin-bottom:5px !important}
  body.fp-album-view:not(.force-landscape) .brand,
  body.fp-album-view:not(.force-landscape) .head-album{
    text-align:center !important;white-space:nowrap !important;overflow:hidden !important;text-overflow:ellipsis !important
  }
  body.fp-album-view:not(.force-landscape) .mobile-player-topnav{
    display:grid !important;grid-template-columns:auto 14px auto auto;align-items:center;justify-content:center;
    gap:7px;margin:1px 0 8px;width:100%
  }
  body.fp-album-view:not(.force-landscape) .mobile-player-topnav .tab{
    min-width:92px;padding:9px 14px;font-size:.88rem;white-space:nowrap;font-weight:700
  }
  body.fp-album-view:not(.force-landscape) .mobile-nav-gap{display:block;width:14px;height:1px}
  body.fp-album-view:not(.force-landscape) .mode-row{display:none !important}
  body.fp-album-view:not(.force-landscape) .cover-nav-row{
    display:flex !important;align-items:stretch !important;justify-content:flex-start !important;gap:12px !important;width:100% !important
  }
  body.fp-album-view:not(.force-landscape) .cover-nav-row .cover-shell{
    flex:0 0 min(56vw,300px) !important;width:min(56vw,300px) !important;max-width:300px !important;margin:0 !important
  }
  body.fp-album-view:not(.force-landscape) .mobile-player-nav{display:none !important}
  body.fp-album-view:not(.force-landscape) .mobile-cover-controls{
    display:flex !important;flex:1 1 0;min-width:0;flex-direction:column;justify-content:flex-end;align-items:stretch;
    padding:0;margin:0;position:relative
  }
  body.fp-album-view:not(.force-landscape) .mobile-mode-choices{
    display:flex;flex-direction:column;gap:8px;align-items:stretch;position:absolute;left:0;right:0;top:50%;transform:translateY(-50%)
  }
  body.fp-album-view:not(.force-landscape) .mobile-mode-btn{
    width:100%;min-height:38px;padding:7px 7px;font-size:.75rem;line-height:1.12;text-align:center
  }
  body.fp-album-view:not(.force-landscape) .mobile-mode-btn.on{
    border-color:var(--accent);box-shadow:0 0 0 1px var(--accent) inset
  }
  body.fp-album-view:not(.force-landscape) .mobile-side-choices{
    display:flex;align-items:center;justify-content:center;gap:7px;flex-wrap:wrap;padding-bottom:1px
  }
  body.fp-album-view:not(.force-landscape) .mobile-side-choices .tab{
    flex:1 1 74px;min-width:0;max-width:112px;padding:7px 7px;font-size:.74rem
  }
  body.fp-album-view:not(.force-landscape) .side{margin-top:6px !important}
  body.fp-album-view:not(.force-landscape) .tabs{display:none !important}
}


/* APK_038 — Lecture : conserver la 035c, retirer le doublon meta et centrer réellement la pochette. */
body.fp-album-view .left{
  display:flex;
  flex-direction:column;
  min-height:0;
  height:100%;
}
body.fp-album-view .mode-row{
  margin-top:18px !important;
  margin-bottom:14px !important;
  flex:0 0 auto;
}
body.fp-album-view .cover-nav-row{
  flex:1 1 auto;
  min-height:0;
  display:flex;
  align-items:center;
  justify-content:center;
}
body.fp-album-view .cover-nav-row .cover-shell{
  align-self:center;
}
@media(max-width:700px) and (orientation:portrait){
  body.fp-album-view:not(.force-landscape) .left{
    height:auto;
  }
  body.fp-album-view:not(.force-landscape) .mode-row{
    margin-top:12px !important;
    margin-bottom:10px !important;
  }
  body.fp-album-view:not(.force-landscape) .cover-nav-row{
    flex:0 0 auto;
    align-items:stretch !important;
  }
}

 /* The existing header title IS the source switcher: no additional row. */
 .head-identity{position:relative}
 #brand.source-title{appearance:none;-webkit-appearance:none;display:inline-flex;align-items:center;justify-content:center;gap:.36em;max-width:100%;border:0;background:transparent;color:inherit;padding:0 3px;cursor:pointer;font-family:inherit;font-size:1.16rem;font-weight:800;line-height:1.12;text-align:inherit;overflow-wrap:anywhere}
 #brand.source-title:after{content:'▾';font-size:.64em;opacity:.70;flex:none}
 #brand.source-title:focus-visible{outline:2px solid var(--accent,#6aab8b);outline-offset:3px;border-radius:4px}
 .quick-source-menu{display:none;position:absolute;left:0;top:calc(100% + 3px);z-index:90;min-width:min(285px,90vw);max-width:min(380px,94vw);max-height:60vh;overflow:auto;padding:6px;background:#171b20;border:1px solid #485058;border-radius:10px;box-shadow:0 10px 30px #000a;text-align:left}
 .quick-source-menu.show{display:block}
 .quick-source-item{display:block;width:100%;text-align:left;border:0;border-radius:6px;background:transparent;color:#e7e9e9;font:inherit;font-size:.86rem;padding:10px 9px;cursor:pointer;overflow-wrap:anywhere}
 .quick-source-item.on{background:#30443a;color:#bff4cd;font-weight:700}
 .quick-source-item:focus-visible,.quick-source-item:hover{background:#343b42}
 .quick-source-section{font-size:.75rem;font-weight:700;color:#afb8be;padding:8px 9px 5px}
 .quick-source-separator{border-top:1px solid #485058;margin:8px 3px}
 .quick-source-empty{font-size:.8rem;padding:8px;color:#bbb}
 body.fp-album-view #brand.source-title,body.fp-artist-albums-view #brand.source-title{font-size:clamp(1.12rem,2.15vw,1.85rem)}
 @media(max-width:520px){#brand.source-title,body.fp-album-view #brand.source-title,body.fp-artist-albums-view #brand.source-title{font-size:.98rem}}


/* Virtuoso Android 0.903 — réglage des proportions, sans déformation des pochettes. */
:root{--virt-cover-width:150px}
body.virt-900{background:radial-gradient(ellipse at 49% 11%,rgba(78,26,62,.20),transparent 57%),var(--nav-bg)}
body.virt-900:not(.fp-album-view) .wrap{max-width:none;padding:12px clamp(12px,2.1vw,32px) 106px}
body.virt-900:not(.fp-album-view) .head{display:flex;align-items:center;justify-content:space-between;margin-bottom:7px;padding:0 0 3px;border-bottom:1px solid #44303e}
body.virt-900:not(.fp-album-view) .top-center{position:static;transform:none;gap:6px}
body.virt-900:not(.fp-album-view) .head-identity{min-width:175px}
body.virt-900:not(.fp-album-view) #brand.source-title{font-weight:900;font-size:clamp(1.45rem,2.4vw,2.1rem);color:#f5e9f1;letter-spacing:.015em}
body.virt-900:not(.fp-album-view) .version{font-size:.63rem;opacity:.44}
body.virt-900:not(.fp-album-view) .crumb{display:none}
body.virt-900:not(.fp-album-view) .top-right{display:none}
body.virt-900:not(.fp-album-view) .top-right .header-gear{border-radius:14px;border-color:#72465c;background:#291d2a;font-size:1.3rem;min-height:43px}
body.virt-900:not(.fp-album-view) .navbtn,body.virt-900:not(.fp-album-view) .filter-state-capsule{border-radius:999px}
body.virt-900:not(.fp-album-view) #content>.album-toolbar,body.virt-900:not(.fp-album-view) #content>.artist-album-sortbar{display:none!important}
.virt-library-tools{display:grid;grid-template-columns:minmax(0,1fr) minmax(290px,40%) 49px;grid-template-rows:47px 47px;align-items:center;gap:7px 16px;margin:6px 0 14px;padding:7px 2px 13px;border-bottom:1px solid #44303e}
.virt-library-tools .virt-main-controls{grid-column:1;grid-row:1;display:flex;gap:9px;align-items:center;min-width:0}
.virt-library-tools .virt-filters{grid-column:1;grid-row:2;display:flex;align-items:center;gap:7px;min-width:0}
.virt-library-tools button,.virt-library-tools select{font-family:inherit;color:#e9dce5}
.virt-library-tools .virt-chip,.virt-library-tools .virt-sort{background:#211b27;border:1px solid #533b53;border-radius:999px;padding:10px 13px;min-height:38px;white-space:nowrap;cursor:pointer;font-weight:600}
.virt-library-tools .virt-chip:disabled{opacity:.55;cursor:not-allowed}.virt-library-tools .virt-chip.on,.virt-library-tools .virt-sort.on{background:#71304e;border-color:#bb6190;color:#fff}
.virt-library-tools .virt-sort{max-width:230px;cursor:pointer}
.virt-library-tools .virt-filter-select{display:none;background:#71304e;border:1px solid #bb6190;border-radius:999px;padding:8px 12px;max-width:130px}
.virt-cover-sizer{display:flex;align-items:center;gap:12px;width:clamp(200px,27vw,440px);min-width:0;max-width:100%;border:1px solid #855270;background:#2b1b2c;border-radius:999px;padding:8px 17px;color:#f7e9ef;box-shadow:0 0 0 1px #6d3d5533 inset}
.virt-cover-sizer input{flex:1;min-width:0;accent-color:#de75a9;cursor:pointer;touch-action:pan-y}
.virt-cover-sizer .small-grid{font-size:12px;opacity:.70;line-height:1}.virt-cover-sizer .large-grid{font-size:24px;line-height:1}
.virt-stats{grid-column:2;grid-row:1/3;display:flex;flex-direction:column;gap:4px;align-items:flex-end;justify-content:center;padding-right:12px;border-right:1px solid #644157;color:#d4c4cf;font-size:clamp(.7rem,.95vw,.86rem);font-variant-numeric:tabular-nums}
.virt-stats>div{display:flex;justify-content:flex-end;gap:9px;width:100%;white-space:nowrap}.virt-stats b{color:#fbecf5;font-weight:750}
.virt-right-actions{grid-column:3;grid-row:1/3;display:flex;flex-direction:column;gap:7px;align-items:stretch;justify-content:center}
.virt-search-btn,.virt-settings-btn{border-radius:13px;border:1px solid #69445b;background:#30202e;color:#f7e9ef;min-width:40px;height:39px;font-size:1.25rem;cursor:pointer}
.virt-search-dialog{border:1px solid #704a61;border-radius:18px;background:#191821;color:#fff;padding:20px;width:min(500px,92vw);box-shadow:0 20px 80px #000b}.virt-search-dialog::backdrop{background:#0009}
.virt-search-dialog input{width:100%;padding:13px 16px;color:#fff;background:#24222e;border:1px solid #71536c;border-radius:12px;margin:10px 0}.virt-search-dialog button{background:#67364c;color:#fff;border:0;border-radius:10px;padding:9px 18px}
body.virt-900 .all-album-grid,body.virt-900 .album-grid,body.virt-900.fp-artists-view #content>.grid{display:grid!important;grid-template-columns:repeat(auto-fill,minmax(var(--virt-cover-width),1fr))!important;gap:14px!important}
body.virt-900 .all-album-grid .thumb,body.virt-900 .album-grid .thumb,body.virt-900.fp-artists-view #content>.grid .thumb{width:100%!important;aspect-ratio:1.07!important;object-fit:cover;border-radius:12px!important}
body.virt-900:not(.fp-album-view) .all-album-grid .card,body.virt-900:not(.fp-album-view) .album-grid .card,body.virt-900.fp-artists-view #content>.grid .card{border-radius:15px;overflow:hidden;box-shadow:0 7px 16px #0005;transition:transform .13s,border-color .13s}
body.virt-900:not(.fp-album-view) .all-album-grid .card:active,body.virt-900.fp-artists-view #content>.grid .card:active{transform:scale(.975)}
/* 0.902: ratio vertical à droite de la taille, sur les deux lignes, sans toucher aux moteurs. */
.virt-library-tools{grid-template-columns:minmax(0,1fr) 42px minmax(170px,21%) 49px;column-gap:12px}
.virt-stats{grid-column:3;grid-row:1/3}
.virt-right-actions{grid-column:4;grid-row:1/3}
.virt-ratio-sizer{grid-column:2;grid-row:1/3;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:6px;align-self:stretch;min-height:96px;width:42px;padding:7px 6px;border:1px solid #855270;border-radius:999px;background:#2b1b2c;color:#f7e9ef}
.virt-ratio-sizer input{writing-mode:vertical-lr;direction:rtl;appearance:slider-vertical;-webkit-appearance:slider-vertical;width:22px;min-height:50px;height:100%;flex:1;accent-color:#de75a9;cursor:pointer;touch-action:none}
.virt-ratio-sizer .ratio-icon{display:block;box-sizing:border-box;flex-shrink:0;width:17px;height:12px;border:1.5px solid currentColor;border-radius:2px;opacity:.8}
.virt-ratio-sizer .ratio-icon.square{width:12px;height:12px}
body.virt-900 .all-album-grid .thumb,body.virt-900 .album-grid .thumb{aspect-ratio:var(--virt-cover-ratio,1.07)!important;object-fit:cover!important;object-position:center!important}
@media(max-width:1020px){.virt-ratio-sizer{grid-column:2;grid-row:1/3}.virt-right-actions{grid-column:3;grid-row:1/3}.virt-stats{grid-column:1/4;grid-row:3}.virt-library-tools{grid-template-columns:minmax(0,1fr) 42px 49px;grid-template-rows:auto auto auto}.virt-cover-sizer{width:min(46vw,410px)}}
@media(max-width:740px){.virt-ratio-sizer{width:38px;min-height:85px}.virt-library-tools{grid-template-columns:minmax(0,1fr) 38px 45px;column-gap:7px}}
@media(max-width:1020px){.virt-library-tools{grid-template-columns:minmax(0,1fr) 49px;grid-template-rows:auto auto auto}.virt-stats{grid-column:1;grid-row:3;flex-direction:row;justify-content:space-between;align-items:center;border-right:0;border-top:1px solid #453340;padding:9px 0 0;flex-wrap:wrap}.virt-stats>div{width:auto}.virt-right-actions{grid-column:2;grid-row:1/3}.virt-cover-sizer{width:min(46vw,410px)}}
@media(max-width:740px){.virt-library-tools .virt-chip{display:none}.virt-library-tools .virt-filter-select{display:block}.virt-library-tools .virt-main-controls{flex-wrap:wrap}.virt-cover-sizer{width:100%}.virt-library-tools{gap:9px}.virt-stats{font-size:.69rem;gap:7px}}
 .virt-library-tools .virt-ratio-sizer{grid-column:2;grid-row:1/3}.virt-library-tools .virt-right-actions{grid-column:4;grid-row:1/3}.virt-library-tools .virt-stats{grid-column:3;grid-row:1/3}
@media(max-width:1020px){.virt-library-tools{grid-template-columns:minmax(0,1fr) 42px 49px;grid-template-rows:auto auto auto}.virt-library-tools .virt-ratio-sizer{grid-column:2;grid-row:1/3}.virt-library-tools .virt-right-actions{grid-column:3;grid-row:1/3}.virt-library-tools .virt-stats{grid-column:1/4;grid-row:3}}
@media(max-width:740px){.virt-library-tools{grid-template-columns:minmax(0,1fr) 38px 45px}}

/* 0.906: Virtuoso moves into the library command strip; the old navigation stays
   until the planned 0.911 removal. Other views retain the original switcher. */
body.virt-900:is(.fp-artists-view,.fp-all-albums-view,.fp-artist-albums-view) .head-identity{visibility:hidden}
.virt-source-control{position:relative;flex:0 0 auto;z-index:45}
.virt-toolbar-brand{appearance:none;-webkit-appearance:none;display:inline-flex;align-items:center;justify-content:center;gap:7px;min-height:40px;padding:5px 15px;border:1px solid #b7648b;border-radius:22px;background:linear-gradient(140deg,#351d30,#171923);color:#f7eaf1;font-family:inherit;font-weight:900;font-size:clamp(1rem,1.7vw,1.42rem);line-height:1.1;cursor:pointer;white-space:nowrap;box-shadow:0 0 0 1px #753b5c55 inset}
.virt-toolbar-brand:focus-visible{outline:2px solid #e38caf;outline-offset:2px}
.virt-source-control .quick-source-menu{top:calc(100% + 6px)}
.virt-library-tools .virt-main-controls{gap:8px;flex-wrap:wrap}
@media(max-width:850px){.virt-toolbar-brand{font-size:1rem;padding:5px 10px}.virt-source-control{max-width:100%}}
/* 0.907: artist grouping has its own toolbar dropdown, not the library menu. */
.virt-artist-control{position:relative;flex:0 0 auto;z-index:44}
.virt-artist-button{appearance:none;min-height:40px;padding:5px 14px;border:1px solid #855270;border-radius:22px;background:#2b1b2c;color:#f7e9ef;font:inherit;font-weight:700;cursor:pointer;white-space:nowrap}
.virt-artist-button:focus-visible{outline:2px solid #e38caf;outline-offset:2px}
.virt-artist-menu{display:none;position:absolute;top:calc(100% + 6px);left:0;min-width:205px;max-width:85vw;padding:6px;border:1px solid #855270;border-radius:12px;background:#211923;box-shadow:0 12px 30px #0009;z-index:70}
.virt-artist-menu.show{display:block}
.virt-artist-menu button{display:block;width:100%;padding:11px 12px;background:none;border:0;border-radius:8px;color:#f7e9ef;text-align:left;font:inherit;cursor:pointer}
.virt-artist-menu button.on,.virt-artist-menu button:focus-visible{background:#67364c}
body.virt-900:is(.fp-artists-view,.fp-all-albums-view,.fp-artist-albums-view) #artistGroupingNav{visibility:hidden;pointer-events:none}
/* 0.909: three-position release-to-select pill. */
.virt-library-tools .virt-main-controls{flex-wrap:nowrap;gap:9px;min-width:0}
.virt-nav-separator{flex:0 0 1px;align-self:center;height:30px;background:linear-gradient(transparent,#c17a9c 20%,#c17a9c 80%,transparent);opacity:.82;margin:0 3px}
.virt-nav-pill{position:relative;display:flex;align-items:center;flex:0 1 auto;min-width:0;max-width:min(55vw,460px);gap:4px;padding:3px 5px;border:1px solid #89516f;border-radius:999px;background:linear-gradient(180deg,#392437,#1d1b28);box-shadow:inset 0 1px 1px #edb1d21c,0 3px 11px #0005;overflow:visible;touch-action:pan-y;user-select:none;-webkit-user-select:none}
.virt-nav-pill::-webkit-scrollbar{display:none}
.virt-nav-pill .virt-artist-button,.virt-nav-pill .virt-albums-button,.virt-nav-pill .virt-filters-button{min-height:36px;padding:6px 13px;border:1px solid transparent;border-radius:999px;background:transparent;color:#eee1ea;white-space:nowrap;font:inherit;font-weight:700;cursor:pointer}
.virt-nav-pill .virt-artist-button.active,.virt-nav-pill .virt-albums-button.active,.virt-nav-pill .virt-filters-button.active,.virt-nav-pill [data-virt-target].preview{background:#71304e;border-color:#bd6c95;color:#fff;box-shadow:0 1px 7px #0005}
.virt-nav-pill .virt-artist-control{position:static}
.virt-nav-pill.menu-open{overflow:visible}
.virt-nav-pill .virt-artist-menu{left:0;top:calc(100% + 8px)}
body.virt-900:is(.fp-artists-view,.fp-all-albums-view,.fp-artist-albums-view) .top-center [data-nav="albums"]{visibility:hidden;pointer-events:none}
@media(max-width:850px){.virt-nav-pill{max-width:min(56vw,405px)}.virt-nav-pill .virt-artist-button,.virt-nav-pill .virt-albums-button,.virt-nav-pill .virt-filters-button{padding:6px 10px}}

/* 0.909: Playlist occupies the former Recents position in the second row. */
.virt-library-tools .virt-playlist-mobile{display:none;border:1px solid #533b53;background:#211b27;border-radius:999px;padding:9px 13px;min-height:38px;font-weight:700;white-space:nowrap}
@media(max-width:740px){.virt-library-tools .virt-playlist-mobile{display:inline-flex;align-items:center}.virt-library-tools .virt-main-controls{flex-wrap:nowrap}}
.virt-nav-pill [data-virt-target]{touch-action:pan-y}

/* 0.904: restrained album listening indicators (never distort artwork). */
body.virt-900 .album-card.virt-album-untracked{--virt-album-outline:rgba(133,142,156,.42)}
body.virt-900 .album-card.virt-album-played{--virt-album-outline:rgba(72,157,137,.75)}
body.virt-900 .album-card.virt-album-playing{--virt-album-outline:rgba(221,101,150,.96)}
/* 0.907: outline only the artwork, never the caption or the card container. */
body.virt-900 .album-card[class*="virt-album-"]{outline:none!important;box-shadow:none!important;overflow:visible}
body.virt-900 .album-card[class*="virt-album-"] .thumb,
body.virt-900 .album-card[class*="virt-album-"] .album-list-thumb{
 box-sizing:border-box;outline:1px solid var(--virt-album-outline);outline-offset:-1px;
 border-radius:10px;box-shadow:0 0 0 1px #0005;
}
body.virt-900 .album-card.virt-album-playing .thumb,
body.virt-900 .album-card.virt-album-playing .album-list-thumb{box-shadow:0 0 0 1px #e785aa55,0 0 14px #cf5b8a26}
/* 0.905: keep grid album captions compact and separate from the thin artwork outline.
   This concerns the album walls only, not the full album title in the player view. */
body.virt-900 .all-album-grid .album-card .ct,
body.virt-900 .album-grid .album-card .ct{
  display:-webkit-box;
  -webkit-box-orient:vertical;
  -webkit-line-clamp:2;
  line-clamp:2;
  overflow:hidden;
  overflow-wrap:anywhere;
  margin-top:14px;
  padding:0 5px;
  line-height:1.2;
}
/* 0.906: provide a safe lower inset for the one-line artist label. */
body.virt-900 .all-album-grid .album-card,
body.virt-900 .album-grid .album-card{box-sizing:border-box;padding-bottom:12px}
body.virt-900 .all-album-grid .album-card .cs{
  box-sizing:border-box;
  padding:0 5px;
  margin-top:5px;
  white-space:nowrap;
  overflow:hidden;
  text-overflow:ellipsis;
}
/* 0.903: vertical calibration slider, narrow visual track and large touch target. */
.virt-ratio-sizer{gap:0!important;padding:5px 8px!important;width:38px!important;border-radius:999px!important}
.virt-ratio-sizer input{min-height:76px!important;height:100%!important;flex:1;min-width:18px;max-width:24px;touch-action:none}
body.virt-900 .all-album-grid .thumb,body.virt-900 .album-grid .thumb,body.virt-900.fp-artists-view #content>.grid .thumb{aspect-ratio:var(--virt-cover-ratio,1.07)!important;object-fit:cover!important;object-position:center!important}

/* 0.910 — single compact toolbar; no change to player/detail views. */
/* 0.911: the legacy header is hidden ONLY on library navigation screens.
   Keep it visible on the player/detail screen and every unrelated screen. */
body.virt-900.fp-library-navigation .head{display:none!important}
/* Keep only the two-position library pill highlighted when its view is active. */
.virt-910 .virt-nav-pill .virt-artist-button[aria-pressed="true"],
.virt-910 .virt-nav-pill .virt-albums-button[aria-pressed="true"]{color:#fff!important;text-shadow:0 0 4px #fff7}
.virt-910 .virt-nav-pill .virt-artist-button[aria-pressed="false"],
.virt-910 .virt-nav-pill .virt-albums-button[aria-pressed="false"]{color:#e4d4de!important}
.virt-library-tools.virt-910{display:flex!important;flex-direction:column!important;gap:0!important;grid-template-columns:none!important;grid-template-rows:none!important;padding:7px 0 12px!important;margin:0 0 12px!important;position:relative;z-index:30}
.virt-910 .virt-main-controls{display:flex!important;gap:clamp(5px,.9vw,14px)!important;align-items:center;flex-wrap:nowrap!important;width:100%;min-width:0}
.virt-910 .virt-source-control{flex:none;z-index:60}
.virt-910 .virt-nav-pill{flex:none!important;max-width:none!important;padding:3px!important;gap:0!important;overflow:visible;touch-action:pan-y;position:relative}
.virt-910 .virt-nav-pill .virt-pill-glider{position:absolute;top:3px;bottom:3px;left:0;border:1px solid #d57aa1;border-radius:999px;background:linear-gradient(125deg,#b63159,#72304f);box-shadow:0 1px 8px #0005;pointer-events:none;transition:transform .18s ease,width .18s ease;z-index:0}
.virt-910 .virt-nav-pill .virt-artist-control,.virt-910 .virt-nav-pill .virt-albums-button{position:relative;z-index:1}
.virt-910 .virt-nav-pill .virt-artist-button,.virt-910 .virt-nav-pill .virt-albums-button{min-height:39px;background:none!important;border-color:transparent!important;box-shadow:none!important;position:relative;z-index:1;padding:6px clamp(8px,1.15vw,17px)!important}

/* 0.915 — global album wall: explicit view-bound active state.
   The artist-specific wall keeps the working 0.914 behavior unchanged.
   A selector based on the body view class does not depend on late JS repaint. */
body.virt-900.fp-all-albums-view .virt-910 .virt-nav-pill:not(.virt-pill-dragging) .virt-albums-button{
 background:linear-gradient(125deg,#b63159,#72304f)!important;
 border-color:#d57aa1!important;
 box-shadow:0 1px 8px #0005!important;
 color:#fff!important;
}
body.virt-900.fp-all-albums-view .virt-910 .virt-nav-pill:not(.virt-pill-dragging) .virt-artist-button{
 background:none!important;
 border-color:transparent!important;
 box-shadow:none!important;
}

/* 0.914 — robust library tab highlight. The active button owns the visual state;
   the floating glider is only shown while the user actually drags.
   This bypasses stacking-context/offset anomalies after library re-rendering. */
.virt-910 .virt-nav-pill .virt-pill-glider{opacity:0;z-index:3}
.virt-910 .virt-nav-pill .virt-artist-button.virt-selected,
.virt-910 .virt-nav-pill .virt-albums-button.virt-selected{
 background:linear-gradient(125deg,#b63159,#72304f)!important;
 border-color:#d57aa1!important;
 box-shadow:0 1px 8px #0005!important;
 color:#fff!important;
}
.virt-910 .virt-nav-pill.virt-pill-dragging .virt-pill-glider{opacity:1}
.virt-910 .virt-nav-pill.virt-pill-dragging .virt-artist-button.virt-selected,
.virt-910 .virt-nav-pill.virt-pill-dragging .virt-albums-button.virt-selected{
 background:none!important;border-color:transparent!important;box-shadow:none!important;
}

.virt-910 .virt-artist-menu{z-index:80;top:calc(100% + 9px)}
.virt-910 .virt-search-btn,.virt-910 .virt-icon-btn{width:43px;min-width:43px;height:43px;border:1px solid #855270;border-radius:22px;background:#2b1b2c;color:#f7e9ef;font-size:1.35rem;cursor:pointer}
.virt-910 .virt-tool-button{white-space:nowrap;min-height:43px;border:1px solid #855270;border-radius:999px;background:#2b1b2c;color:#f7e9ef;padding:8px 15px;font:inherit;font-weight:650;cursor:pointer}
.virt-910 .virt-visual-control,.virt-910 .virt-sort-control{position:relative;flex:none;z-index:49}
.virt-910 .virt-visual-control{margin-left:auto}
.virt-910 .virt-sort-capsule{display:flex;align-items:center;border:1px solid #855270;border-radius:999px;background:#2b1b2c;overflow:hidden}
.virt-910 .virt-sort-capsule .virt-sort-trigger{border:0;border-radius:0;background:transparent;padding-left:11px}
.virt-910 .virt-sort-reverse{min-height:40px;min-width:35px;border:0;border-right:1px solid #68445a;background:transparent;color:#f7e9ef;font-size:1.3rem;cursor:pointer}
.virt-910 .virt-visual-pop,.virt-910 .virt-sort-pop{position:absolute;top:calc(100% + 7px);right:0;background:#211923;border:1px solid #855270;border-radius:14px;padding:10px;min-width:230px;max-width:min(85vw,390px);box-shadow:0 12px 35px #000a;z-index:90}
.virt-910 [hidden]{display:none!important}
.virt-910 .virt-visual-pop button,.virt-910 .virt-sort-pop button{display:block;text-align:left;width:100%;padding:10px 12px;border:0;border-radius:8px;background:transparent;color:#f7e9ef;font:inherit;cursor:pointer}
.virt-910 .virt-visual-pop button:active,.virt-910 .virt-sort-pop button:active{background:#71304e}
.virt-910 .virt-visual-pop label{font-size:.85rem;display:block;margin:10px 0 5px}
/* 0.916 — simplified visual panel: two horizontal sliders, one under the other. */
.virt-910 .virt-search-btn{display:inline-flex;align-items:center;justify-content:center;padding:0;line-height:1}
.virt-910 .virt-sort-trigger:disabled{opacity:1;color:#f7e9ef;cursor:default}
.virt-910 .virt-sort-chevron[hidden]{display:none!important}
.virt-910 .virt-visual-pop{min-width:320px;display:flex;flex-direction:column;gap:15px;padding:16px 18px}
.virt-910 .virt-visual-size,.virt-910 .virt-visual-ratio{display:flex;flex-direction:column;gap:8px}
.virt-910 .virt-visual-size label{color:#f1a5ce;font-weight:700;margin:0}
.virt-910 .virt-visual-ratio label{color:#8ed9ef;font-weight:700;margin:0}
.virt-910 .virt-visual-size #virtCoverRange,.virt-910 .virt-visual-ratio #virtRatioRange{display:block;width:78%;min-width:170px;max-width:265px;touch-action:none}
.virt-910 .virt-visual-size #virtCoverRange{accent-color:#f1a5ce}
.virt-910 .virt-visual-ratio #virtRatioRange{accent-color:#8ed9ef}
/* 0.919 — explicit first search result to restore the full album wall. */
.virt-all-albums-reset{display:flex;align-items:center;justify-content:flex-start;margin:9px 0 14px;padding:0 4px}
.virt-all-albums-reset button{font:inherit;font-weight:700;color:#f8eaf2;background:#342337;border:1px solid #ae668a;border-radius:999px;padding:10px 20px;min-height:44px;cursor:pointer;box-shadow:0 1px 7px #0005}
.virt-all-albums-reset button:active{background:#71304e}

.virt-910 .virt-extra-row{width:100%;display:flex;gap:14px;align-items:center;justify-content:space-between;padding:12px 3px 0;flex-wrap:wrap}
.virt-910 .virt-filters{display:flex!important;gap:7px;align-items:center;flex-wrap:wrap;grid-column:auto!important;grid-row:auto!important}
.virt-910 .virt-chip{display:inline-flex!important;align-items:center}
.virt-910 .virt-stats{display:flex!important;grid-column:auto!important;grid-row:auto!important;flex-direction:row;flex-wrap:wrap;gap:12px;border:0;padding:0}
.virt-910 .virt-stats>div{width:auto}
@media(max-width:790px){.virt-910 .virt-main-controls{gap:5px!important}.virt-910 .virt-toolbar-brand{padding:5px 8px;font-size:.92rem}.virt-910 .virt-tool-button{padding:7px 9px;font-size:.8rem}.virt-910 .virt-search-btn,.virt-910 .virt-icon-btn{min-width:35px;width:35px}.virt-910 .virt-nav-pill .virt-artist-button,.virt-910 .virt-nav-pill .virt-albums-button{font-size:.82rem;padding:5px 7px!important}}

/* Virtuoso 0.921 — Lecture: 4 calm panels / permanent transport bar.
   UI-only layout: existing audio, queue, VU, lyrics, USB & UPnP handlers are retained. */
.virt-921-nav{display:none}
@media (min-width:900px) and (orientation:landscape){
  body.fp-album-view{overflow:hidden!important;height:100dvh!important;padding-bottom:0!important}
  body.fp-album-view .wrap{max-width:none!important;width:100%!important;height:calc(100dvh - 60px)!important;overflow:hidden!important;padding:73px 18px 0!important;box-sizing:border-box!important;display:flex!important;flex-direction:column!important}
  body.fp-album-view .head,
  body.fp-album-view.player-scroll-compact .head{display:grid!important;grid-template-columns:minmax(0,42fr) minmax(0,58fr)!important;gap:12px!important;margin:0!important;max-height:none!important;height:98px!important;flex:0 0 98px!important;opacity:1!important;overflow:visible!important;pointer-events:auto!important;transition:none!important}
  body.fp-album-view .head-identity{grid-column:1!important;min-width:0!important;display:flex!important;align-items:center!important;justify-content:center!important;border:1px solid #34343f!important;border-radius:16px!important;background:var(--player-panel)!important;padding:10px 18px!important}
  body.fp-album-view .head-identity .brand{font-size:clamp(1.3rem,2.3vw,2.2rem)!important;white-space:normal!important;overflow-wrap:anywhere!important}
  body.fp-album-view .head-album{display:flex!important;grid-column:2!important;align-items:center!important;justify-content:center!important;text-align:center!important;font-size:clamp(1.15rem,2.2vw,2.05rem)!important;line-height:1.15!important;border:1px solid #34343f!important;border-radius:16px!important;background:var(--player-panel)!important;padding:10px 18px!important;min-width:0!important}
  /* 0.934 — Lecture: small headings with paired rules, no new navigation.
     The extra 10px panel height consumes the former 10px gap below. */
  body.fp-album-view .head-identity,
  body.fp-album-view .head-album{flex-direction:column!important;gap:7px!important}
  body.fp-album-view .head-identity .version{display:none!important}
  body.fp-album-view .head-identity::before,
  body.fp-album-view .head-album::before{
    display:block;flex:none;width:min(78%,370px);height:20px;
    text-align:center;font-size:14px;font-weight:450;line-height:20px;
    color:#ebe6e9;letter-spacing:.01em;
    background:linear-gradient(#66616c,#66616c) left center / 34% 1px no-repeat,
               linear-gradient(#66616c,#66616c) right center / 34% 1px no-repeat;
  }
  body.fp-album-view .head-identity::before{content:"Artiste"}
  body.fp-album-view .head-album::before{content:"Album"}
  body.fp-album-view #brand.source-title::after{content:none!important;display:none!important}
  body.fp-album-view #content{height:auto!important;min-height:0!important;flex:1 1 auto!important;display:flex!important;flex-direction:column!important}
  /* 0.922: a true top navigation row, separate from the four playback panels. */
  body.fp-album-view .virt-921-nav{display:flex!important;position:fixed!important;inset:0 0 auto 0!important;width:100%!important;height:62px!important;min-height:62px!important;box-sizing:border-box!important;padding:0 30px!important;margin:0!important;justify-content:space-between!important;align-items:center!important;z-index:100!important;background:#0c0d12!important;border-bottom:1px solid #2c2930!important;pointer-events:auto!important}
  body.fp-album-view .virt-921-nav-brand{border:0!important;background:transparent!important;box-shadow:none!important;display:flex;align-items:center;gap:10px;padding:0!important;color:#f3f1f3!important;font:inherit;font-size:clamp(1.15rem,1.75vw,1.65rem)!important;font-weight:750!important;white-space:nowrap;cursor:pointer;z-index:1}
  body.fp-album-view .virt-921-mark{font-family:inherit;font-style:italic;font-size:1.65em;line-height:1;color:#b43762;font-weight:800;letter-spacing:-.1em;padding-right:.14em}
  body.fp-album-view .virt-921-nav-links{position:absolute;left:50%;top:50%;transform:translate(-50%,-50%);display:flex;align-items:center;justify-content:center;gap:clamp(10px,2vw,30px);white-space:nowrap}
  body.fp-album-view .virt-921-nav-btn{display:inline-flex!important;align-items:center!important;justify-content:center!important;gap:10px!important;min-height:42px!important;min-width:135px!important;border:1px solid transparent!important;background:transparent!important;box-shadow:none!important;color:#ece9ed!important;border-radius:14px!important;padding:9px 18px!important;font:inherit;font-size:clamp(.85rem,1.05vw,1.05rem)!important;font-weight:500!important;cursor:pointer}
  body.fp-album-view .virt-921-nav-btn.on{background:#421c2c!important;border-color:#703046!important;color:#fff!important;box-shadow:inset 0 0 0 1px #572538!important}
  body.fp-album-view .virt-921-nav-symbol{font-size:1.5em;line-height:1;display:inline-flex;align-items:center;justify-content:center}
  @media(max-width:1070px){body.fp-album-view .virt-921-nav-brand{font-size:1.1rem!important}body.fp-album-view .virt-921-nav-links{left:57%;gap:5px}body.fp-album-view .virt-921-nav-btn{min-width:105px!important;padding:8px 10px!important;gap:5px!important}}
  body.fp-album-view .player-layout{display:grid!important;grid-template-columns:minmax(0,42fr) minmax(0,58fr)!important;gap:12px!important;height:100%!important;max-height:none!important;min-height:0!important;align-items:stretch!important;overflow:hidden!important}
  body.fp-album-view .player-layout>.divider{display:none!important}
  body.fp-album-view .player-layout>.left,body.fp-album-view .player-layout>.side{background:var(--player-panel)!important;border:1px solid #34343f!important;border-radius:16px!important;min-width:0!important;min-height:0!important;height:100%!important;overflow:hidden!important;padding:12px 16px!important;box-shadow:0 8px 26px #0004!important}
  body.fp-album-view .player-layout>.left{display:flex!important;flex-direction:column!important;align-items:stretch!important}
  body.fp-album-view .mode-row,body.fp-album-view.player-scroll-compact .mode-row{display:flex!important;flex:none!important;max-height:none!important;margin:0 0 8px!important;padding:0!important}
  body.fp-album-view .cover-nav-row{display:flex!important;flex:1 1 auto!important;min-height:0!important;flex-direction:column!important;justify-content:flex-start!important;overflow:hidden!important}
  body.fp-album-view .cover-nav-row .cover-shell{width:auto!important;height:auto!important;max-height:min(43dvh,440px)!important;max-width:min(100%,43dvh,440px)!important;min-height:0!important;aspect-ratio:1!important;flex:0 1 auto!important;align-self:center!important;margin:0 auto!important}
  body.fp-album-view .cover-nav-row .cover{width:100%!important;height:100%!important;object-fit:contain!important}
  body.fp-album-view .cover-nav-row .art-tools{flex:0 0 auto!important;display:flex!important;justify-content:center!important;gap:9px!important;margin:10px 0 5px!important;flex-wrap:wrap!important}
  body.fp-album-view .cover-nav-row .art-tools button{border:1px solid #504252!important;min-width:78px!important;width:auto!important;height:34px!important;padding:6px 10px!important;color:#eee!important;background:#241e29!important;border-radius:999px!important;font-size:.76rem!important;font-weight:650!important}
  body.fp-album-view .cover-nav-row .art-tools button svg{display:none!important}
  body.fp-album-view #qualityAudioButton::after{content:'Moteur'}
  body.fp-album-view #castAudioButton::after{content:'Sortie'}
  body.fp-album-view #playerVisualToggle::after{content:'Vu-mètres'}
  body.fp-album-view .cover-nav-row .art-tools button:last-child::after{content:'Infos techniques'}
  body.fp-album-view .cover-nav-row .art-tools #playerVisualToggle{position:static!important;box-shadow:none!important;transform:none!important;display:inline-flex!important;align-items:center!important;justify-content:center!important}
  body.fp-album-view .meta{flex:none!important;margin-top:6px!important}
  body.fp-album-view .player-layout>.side{display:flex!important;flex-direction:column!important}
  body.fp-album-view .side .tabs{display:flex!important;flex:none!important;justify-content:center!important;flex-wrap:wrap!important;gap:8px!important;margin:0 0 10px!important}
  body.fp-album-view .side .tabs .tab{font-size:.82rem!important;padding:8px 10px!important}
  body.fp-album-view #sidepanel{flex:1 1 auto!important;height:auto!important;max-height:none!important;min-height:0!important;overflow-y:auto!important;overscroll-behavior:contain!important;padding:8px 10px 80px!important;background:transparent!important;border:0!important;scrollbar-gutter:stable!important}
  body.fp-album-view .miniplayer{bottom:7px!important;height:76px!important}
  body.fp-album-view .mobile-player-topnav{display:none!important}
}
@media (min-width:900px) and (max-height:630px) and (orientation:landscape){
 body.fp-album-view .head,body.fp-album-view.player-scroll-compact .head{height:68px!important;flex-basis:68px!important}
 body.fp-album-view #content{height:auto!important}
 body.fp-album-view .cover-nav-row .cover-shell{max-height:34dvh!important;max-width:34dvh!important}
 body.fp-album-view .player-layout>.left,body.fp-album-view .player-layout>.side{padding:8px 12px!important}
}


/* 0.926: one physical, persistent, shared toolbar for library and playback.
   All pre-existing library controls remain in source for a later, separately-tested reintegration. */
.virt-unified-nav{display:none}
body.virt-900:is(.fp-library-navigation,.fp-album-view) .virt-unified-nav{
 display:flex!important;align-items:center!important;position:fixed!important;
 left:0;right:0;top:0;height:60px;box-sizing:border-box;
 padding:0 clamp(12px,2.1vw,32px);background:#0c0d12;
 border-bottom:1px solid #3c303a;z-index:140!important;overflow:visible;
}
.virt-unified-brand{border:0;background:none;color:#f5e9f1;display:inline-flex;gap:8px;
 align-items:center;padding:3px 5px 3px 0;min-height:45px;font:inherit;
 font-weight:750;cursor:pointer;white-space:nowrap}
.virt-unified-logo{display:flex;align-items:center;justify-content:center;
 color:#d87da5;width:42px;height:42px;flex:none}
.virt-unified-word{font-size:clamp(18px,1.7vw,25px);letter-spacing:.005em}
.virt-unified-chevron{font-size:19px;color:#edc1d5;margin-left:3px}
.virt-unified-nav .quick-source-menu{left:12px;top:calc(100% + 3px);z-index:150}
/* 0.927 — The validated 0.915 pill now lives in the single persistent bar.
   Its existing glider, selected-state and pointer gesture styles are reused unchanged. */
.virt-unified-nav .virt-nav-separator{flex:none;min-width:1px;margin:0 9px;height:30px}
.virt-unified-nav .virt-nav-pill{flex:none;max-width:none;min-width:0;z-index:1}
.virt-unified-nav .virt-artist-menu{z-index:160}
.virt-unified-nav .virt-nav-pill.menu-open{z-index:155}
/* 0.928 — Settings after the Artistes/Albums pill in the single shared bar. */
.virt-unified-settings{display:inline-flex;align-items:center;justify-content:center;flex:none;width:43px;height:43px;padding:0;border:1px solid #855270;border-radius:50%;background:#2b1b2c;color:#f7e9ef;cursor:pointer}
.virt-unified-settings:focus-visible{outline:2px solid #d57aa1;outline-offset:3px}
.virt-unified-settings svg{pointer-events:none}
/* 0.929 — Search button directly after Settings in the unified bar. */
.virt-unified-search{display:inline-flex;align-items:center;justify-content:center;flex:none;width:43px;height:43px;padding:0;border:1px solid #855270;border-radius:50%;background:#2b1b2c;color:#f7e9ef;cursor:pointer}
.virt-unified-search:focus-visible{outline:2px solid #d57aa1;outline-offset:3px}
.virt-unified-search svg{pointer-events:none}
/* 0.930 — Aspect is contextual to Pochettes and right-aligned in the shared bar. */
.virt-unified-aspect{display:none;position:relative;margin-left:auto;flex:none}
body.virt-900.fp-library-navigation .virt-unified-aspect{display:block}
.virt-unified-aspect-trigger{display:inline-flex;align-items:center;justify-content:center;min-height:43px;padding:8px 17px;border:1px solid #855270;border-radius:999px;background:#2b1b2c;color:#f7e9ef;font:inherit;font-weight:650;white-space:nowrap;cursor:pointer}
.virt-unified-aspect-trigger:focus-visible{outline:2px solid #d57aa1;outline-offset:3px}
.virt-unified-aspect-panel{position:absolute;top:calc(100% + 7px);right:0;min-width:320px;max-width:min(85vw,390px);box-sizing:border-box;padding:15px 18px;border:1px solid #855270;border-radius:14px;background:#211923;color:#f7e9ef;box-shadow:0 12px 35px #000a;z-index:180}
.virt-unified-aspect-panel[hidden]{display:none!important}
.virt-unified-aspect-panel label{font-size:.85rem;display:block;margin:4px 0 7px}
.virt-unified-aspect-panel input[type=range]{display:block;width:100%;accent-color:#de75a9;cursor:pointer;touch-action:pan-y}
.virt-unified-aspect-panel .virt-visual-ratio{margin-top:16px}
/* 0.954 — Reuse the validated three-part sort capsule: reversal, fixed Trier, mode.
   A physical separator separates sorting from Aspect. */
.virt-unified-sort{display:none;align-items:stretch;flex:none;overflow:hidden;min-height:43px;border:1px solid #855270;border-radius:999px;background:#2b1b2c;color:#f7e9ef}
body.virt-900.fp-library-navigation .virt-unified-sort{display:inline-flex}
.virt-unified-sort .virt-unified-sort-reverse,
.virt-unified-sort .virt-unified-sort-mode{display:inline-flex;align-items:center;justify-content:center;min-height:41px;border:0;border-radius:0;background:transparent;color:inherit;font:inherit;font-weight:650;cursor:pointer}
.virt-unified-sort .virt-unified-sort-reverse{width:36px;min-width:36px;padding:0 7px;border-right:1px solid #68445a;font-size:1.05rem}
.virt-unified-sort .virt-unified-sort-label{display:inline-flex;align-items:center;justify-content:center;padding:0 13px;font:inherit;font-weight:650;white-space:nowrap}
.virt-unified-sort .virt-unified-sort-mode{min-width:75px;padding:0 12px;border-left:1px solid #68445a}
.virt-unified-sort .virt-unified-sort-mode:disabled{cursor:default;opacity:.5}
.virt-unified-sort-divider{display:none}
body.virt-900.fp-library-navigation .virt-unified-sort-divider{display:block!important;width:1px;min-width:1px;height:30px;margin:0 9px;background:#71636d}
body.virt-900.fp-library-navigation .virt-unified-aspect{margin-left:0}
body.virt-900.fp-library-navigation .virt-unified-volume{margin-right:auto}
/* 0.932 — Vertical alignment of contextual pill labels (Aspect / Plus).
   Keep their geometry and all behavior unchanged. */
.virt-unified-aspect-trigger,
.virt-unified-plus{line-height:1;box-sizing:border-box}
.virt-unified-plus-chevron{line-height:1}
/* 0.932 — The divider before Plus belongs to Pochettes only.
   In Lecture, no separator remains after the shared Search icon. */
body.virt-900.fp-album-view .virt-unified-plus-divider{display:none!important}
/* 0.931 — Plus is the rightmost contextual Pochettes control. The second row
   belongs to the SAME persistent navbar; no duplicated toolbar. */
.virt-unified-plus{display:none;align-items:center;justify-content:center;flex:none;min-height:43px;padding:8px 16px;border:1px solid #855270;border-radius:999px;background:#2b1b2c;color:#f7e9ef;font:inherit;font-weight:650;white-space:nowrap;cursor:pointer}
body.virt-900.fp-library-navigation .virt-unified-plus{display:inline-flex}
/* 0.933 — Lecture-only Paroles / File d'attente switch, to the left of Plus.
   The Pochettes toolbar and its existing divider stay unchanged. */
.virt-unified-lyrics{display:none;align-items:center;justify-content:center;flex:none;min-height:43px;box-sizing:border-box;padding:8px 16px;border:1px solid #855270;border-radius:999px;background:#2b1b2c;color:#f7e9ef;font:inherit;font-weight:650;line-height:1;white-space:nowrap;cursor:pointer}
.virt-unified-lyrics:disabled{opacity:.52;cursor:default}
.virt-unified-lyrics:focus-visible{outline:2px solid #d57aa1;outline-offset:3px}
.virt-unified-lyrics-divider{display:none}
body.virt-900.fp-album-view .virt-unified-lyrics{display:inline-flex;margin-left:auto}
body.virt-900.fp-album-view .virt-unified-lyrics-divider{display:block}
/* 0.932 — Plus remains a common, far-right control in Lecture as well. */
body.virt-900.fp-album-view .virt-unified-plus{display:inline-flex}
body.virt-900.fp-album-view .virt-unified-extra-row:not([hidden]){display:flex;align-items:center;justify-content:flex-end}
body.virt-900.fp-album-view .virt-unified-library-stats,body.virt-900.fp-album-view .virt-unified-genres{display:none}
body.virt-900.fp-album-view.virt-unified-plus-open .wrap{padding-top:157px!important}
/* 0.937 — Keep the existing volume input in the first Lecture navbar row.
   It flexes between Search and Lyrics; space is reserved for Discographie. */
.virt-unified-volume{display:none;min-width:0}
body.virt-900:is(.fp-album-view,.fp-library-navigation) .virt-unified-volume{display:flex;align-items:center;flex:1 1 175px;min-width:75px;max-width:300px;margin:0 13px 0 12px}
body.virt-900:is(.fp-album-view,.fp-library-navigation) .virt-unified-volume .mpf3-volume{display:flex;align-items:center;gap:7px;min-width:0;width:100%;max-width:none;margin:0}
body.virt-900:is(.fp-album-view,.fp-library-navigation) .virt-unified-volume .mpf3-volume input{min-width:0;width:100%;flex:1 1 50px}
body.virt-900:is(.fp-album-view,.fp-library-navigation) .virt-unified-volume .mpf3-volume span:last-child{flex:none;min-width:37px;font-variant-numeric:tabular-nums}
body.virt-900.fp-album-view .virt-unified-lyrics{margin-left:auto}
@media(max-width:900px){body.virt-900:is(.fp-album-view,.fp-library-navigation) .virt-unified-volume{min-width:60px;margin:0 7px;flex-basis:115px}body.virt-900:is(.fp-album-view,.fp-library-navigation) .virt-unified-volume #mpf3-vol-icon{display:none}}
/* 0.936 — Move original engine, output and VU controls into Plus/Lecture.
   Preserve the original button nodes, their ids and event handlers. */
body.virt-900.fp-album-view .virt-unified-extra-row:not([hidden]){justify-content:space-between;gap:14px}
.virt-player-actions{display:none}
body.virt-900.fp-album-view .virt-player-actions{display:flex;align-items:center;gap:10px;flex:none}
body.virt-900.fp-album-view .virt-player-actions .virt-nav-separator{height:28px;margin:0 2px}
body.virt-900.fp-album-view .virt-player-actions button{display:inline-flex!important;align-items:center!important;justify-content:center!important;position:static!important;transform:none!important;box-shadow:none!important;min-height:37px!important;min-width:85px!important;width:auto!important;height:auto!important;padding:8px 12px!important;border:1px solid #855270!important;border-radius:999px!important;background:#2b1b2c!important;color:#f7e9ef!important;font:inherit!important;font-size:.81rem!important;font-weight:650!important;line-height:1!important;cursor:pointer}
body.virt-900.fp-album-view .virt-player-actions button svg{display:none!important}
body.virt-900.fp-album-view .virt-player-actions #qualityAudioButton::after{content:"Moteur"}
body.virt-900.fp-album-view .virt-player-actions #castAudioButton::after{content:"Sortie"}
body.virt-900.fp-album-view .virt-player-actions #playerVisualToggle::after{content:"Vu-mètres"}
body.virt-900.fp-album-view .cover-nav-row .art-tools:empty{display:none!important}
/* 0.953 — Contextual navigation moved out of the track pane. */
.virt-player-context-nav{display:none;align-items:center;gap:9px;flex:none}
body.virt-900.fp-album-view .virt-player-context-nav{display:flex}
.virt-player-context-nav button{padding:8px 13px;min-height:37px;border:1px solid #855270;border-radius:999px;background:#2b1b2c;color:#f7e9ef;font:inherit;font-size:.81rem;font-weight:650;white-space:nowrap;cursor:pointer}
/* 0.935 — technical information in the second, right-aligned Lecture row. */
body.virt-900.fp-album-view .virt-unified-extra-row:not([hidden]){min-height:84px;max-height:84px;padding:7px 24px}
.virt-player-tech{display:none}
body.virt-900.fp-album-view .virt-player-tech{display:grid;grid-template-columns:repeat(2,max-content);column-gap:23px;row-gap:5px;justify-content:end;align-content:center;max-width:100%;color:#f7e9ef;font-size:.81rem;line-height:1.3}
.virt-player-tech>span{white-space:nowrap}
.virt-player-tech b{font-weight:550;color:#bdabb9;margin-right:6px}
@media(min-width:1100px){body.virt-900.fp-album-view .virt-player-tech{grid-template-columns:repeat(4,max-content);column-gap:24px}}
@media(max-width:720px){body.virt-900.fp-album-view .virt-player-tech{grid-template-columns:repeat(2,minmax(0,1fr));font-size:.71rem;gap:5px 10px}body.virt-900.fp-album-view .virt-player-tech>span{overflow:hidden;text-overflow:ellipsis}}
.virt-unified-plus:focus-visible{outline:2px solid #d57aa1;outline-offset:3px}
.virt-unified-plus-chevron{display:inline-block;font-size:.85em;margin-left:7px}
.virt-unified-plus[aria-expanded="true"] .virt-unified-plus-chevron{transform:rotate(180deg)}
.virt-unified-extra-row{display:none;position:absolute;left:0;right:0;top:59px;min-height:54px;box-sizing:border-box;padding:7px clamp(12px,2.1vw,32px);background:#0c0d12;border-bottom:1px solid #3c303a;z-index:139}
body.virt-900.fp-library-navigation .virt-unified-extra-row:not([hidden]){display:flex;align-items:center;justify-content:space-between;gap:16px}
.virt-unified-extra-row[hidden]{display:none!important}
/* 0.932 — Genres belongs to Plus/Pochettes, not to the common top line. */
.virt-unified-genres{flex:none;display:inline-flex;align-items:center;justify-content:center;min-height:38px;box-sizing:border-box;padding:6px 17px;border:1px solid #855270;border-radius:999px;background:#2b1b2c;color:#f7e9ef;font:inherit;font-weight:650;line-height:1;white-space:nowrap;cursor:pointer}
.virt-unified-genres:focus-visible{outline:2px solid #d57aa1;outline-offset:3px}

.virt-unified-library-stats{display:flex;align-items:center;justify-content:flex-end;gap:clamp(12px,2vw,32px);flex-wrap:wrap;color:#d4c4cf;font-size:.85rem}
.virt-unified-library-stats strong{color:#f7e9ef;font-weight:700}
.virt-unified-library-stats span{white-space:nowrap}
.virt-unified-library-stats b{color:#fbecf5;font-variant-numeric:tabular-nums;margin-left:6px}
body.virt-900.fp-library-navigation.virt-unified-plus-open .wrap{padding-top:132px!important}


@media(max-width:720px){
 .virt-unified-nav .virt-nav-separator{margin:0 5px}
 .virt-unified-nav .virt-nav-pill .virt-artist-button,
 .virt-unified-nav .virt-nav-pill .virt-albums-button{font-size:.82rem;padding:5px 7px!important}
}
/* 0.926 temporarily hides the old library toolbar; never deletes its working pill code. */
body.virt-900.fp-library-navigation #content .virt-library-tools.virt-910{display:none!important}
/* Library content starts below the shared header. Player content already reserves 73px. */
body.virt-900.fp-library-navigation .wrap{padding-top:76px!important}
/* Previous player navigation is replaced by the one shared node, not duplicated. */
body.virt-900.fp-album-view .virt-921-nav{display:none!important}
/* 0.938 — Lecture: fixed 60px transport strip, matching the single top navbar.
   The existing transport, seek, cover, and time handlers remain unchanged. */
body.virt-900:is(.fp-album-view,.fp-library-navigation,.fp-playlist-view) .miniplayer,
body.virt-900:is(.fp-album-view,.fp-library-navigation,.fp-playlist-view) .miniplayer.show{
 position:fixed!important;left:0!important;right:0!important;bottom:0!important;top:auto!important;
 transform:none!important;width:100%!important;max-width:none!important;
 height:60px!important;min-height:60px!important;max-height:60px!important;
 box-sizing:border-box!important;padding:0 clamp(12px,2.1vw,32px)!important;
 margin:0!important;border:0!important;border-top:1px solid #3c303a!important;
 border-radius:0!important;background:#0c0d12!important;
 box-shadow:none!important;backdrop-filter:none!important;z-index:140!important;
}
body.virt-900:is(.fp-album-view,.fp-library-navigation,.fp-playlist-view) .miniplayer.show{display:flex!important;align-items:center!important}
body.virt-900:is(.fp-album-view,.fp-library-navigation,.fp-playlist-view) .mini-progress{background:color-mix(in srgb,var(--adaptive-mini-accent,var(--accent)) 36%,transparent)!important}
body.virt-900:is(.fp-album-view,.fp-library-navigation,.fp-playlist-view) .minileft{
 position:absolute!important;left:clamp(12px,2.1vw,32px)!important;top:50%!important;
 transform:translateY(-50%)!important;width:calc(50% - 188px)!important;
 display:flex!important;align-items:center!important;gap:9px!important;
 min-width:0!important;max-width:430px!important;
}
body.virt-900:is(.fp-album-view,.fp-library-navigation,.fp-playlist-view) .miniart{width:42px!important;height:42px!important;flex:none!important;border-radius:7px!important}
body.virt-900:is(.fp-album-view,.fp-library-navigation,.fp-playlist-view) .minititle{font-size:clamp(.75rem,1.05vw,.92rem)!important;line-height:1.13!important}
body.virt-900:is(.fp-album-view,.fp-library-navigation,.fp-playlist-view) .minicontrols{
 position:absolute!important;left:50%!important;top:50%!important;
 transform:translate(-50%,-50%)!important;display:flex!important;
 align-items:center!important;justify-content:center!important;gap:9px!important;
}
body.virt-900:is(.fp-album-view,.fp-library-navigation,.fp-playlist-view) .minicontrols .minibtn{
 width:35px!important;height:35px!important;min-width:35px!important;min-height:35px!important;
}
body.virt-900:is(.fp-album-view,.fp-library-navigation,.fp-playlist-view) .minicontrols .minibtn.main,
body.virt-900:is(.fp-album-view,.fp-library-navigation,.fp-playlist-view) .minicontrols .minibtn:nth-child(3){
 width:43px!important;height:43px!important;min-width:43px!important;min-height:43px!important;
}
body.virt-900:is(.fp-album-view,.fp-library-navigation,.fp-playlist-view) .mini-times-right{
 position:absolute!important;right:clamp(12px,2.1vw,32px)!important;
 top:50%!important;transform:translateY(-50%)!important;
 min-width:145px!important;font-size:.83rem!important;text-align:right!important;
}
body.virt-900:is(.fp-album-view,.fp-library-navigation,.fp-playlist-view) .mini-time-total,
body.virt-900:is(.fp-album-view,.fp-library-navigation,.fp-playlist-view) .mini-time-detail{text-align:right!important}
body.virt-900:is(.fp-album-view,.fp-library-navigation,.fp-playlist-view) .mini-time-detail{margin-top:2px!important}
body.virt-900:is(.fp-album-view,.fp-library-navigation,.fp-playlist-view) .mini-seekzone{height:9px!important;bottom:0!important}
body.virt-900:is(.fp-album-view,.fp-library-navigation,.fp-playlist-view) .toast{bottom:69px!important}
@media(max-width:760px){
 body.virt-900:is(.fp-album-view,.fp-library-navigation,.fp-playlist-view) .minileft{width:calc(50% - 115px)!important}
 body.virt-900:is(.fp-album-view,.fp-library-navigation,.fp-playlist-view) .minicontrols{gap:4px!important}
 body.virt-900:is(.fp-album-view,.fp-library-navigation,.fp-playlist-view) .mini-times-right{min-width:100px!important;font-size:.69rem!important}
}
/* 0.939 — breathing room over the fixed transport, and a reserved Plus control. */
@media (min-width:900px) and (orientation:landscape){
 body.virt-900.fp-album-view .wrap{padding-top:69px!important;padding-bottom:8px!important}
}
body.virt-900:is(.fp-album-view,.fp-library-navigation,.fp-playlist-view) .mini-plus{
 display:inline-flex!important;align-items:center;justify-content:center;
 position:absolute;right:222px;top:50%;transform:translateY(-50%);
 min-width:66px;height:38px;padding:0 13px;
 border:1px solid #855270;border-radius:999px;background:#2b1b2c;
 color:#f7e9ef;font:inherit;font-size:.81rem;font-weight:650;cursor:pointer;
 z-index:5;
}
body.virt-900:is(.fp-album-view,.fp-library-navigation,.fp-playlist-view) .mini-plus[aria-expanded="true"]{background:#421c2c;border-color:#c17a9c}
body.virt-900:is(.fp-album-view,.fp-library-navigation,.fp-playlist-view) .mini-plus-panel{
 position:absolute;bottom:calc(100% + 8px);right:160px;
 padding:12px 16px;border:1px solid #855270;border-radius:12px;
 background:#211923;box-shadow:0 12px 35px #000a;color:#f7e9ef;
 font-size:.83rem;line-height:1.4;z-index:145;max-width:320px;
}
body.virt-900:is(.fp-album-view,.fp-library-navigation,.fp-playlist-view) .mini-plus-panel[hidden]{display:none!important}
body:not(.fp-album-view):not(.fp-library-navigation):not(.fp-playlist-view) .mini-plus,body:not(.fp-album-view):not(.fp-library-navigation):not(.fp-playlist-view) .mini-plus-panel{display:none!important}
@media(max-width:760px){body.virt-900:is(.fp-album-view,.fp-library-navigation,.fp-playlist-view) .mini-plus{right:135px;min-width:52px;padding:0 8px;font-size:.72rem}body.virt-900:is(.fp-album-view,.fp-library-navigation,.fp-playlist-view) .mini-plus-panel{right:8px}}
/* 0.940 — Bottom Plus sits diagonally opposite top Plus and opens upwards.
   Reserve the extra row's 84px above the permanent 60px transport bar. */
body.virt-900:is(.fp-album-view,.fp-library-navigation,.fp-playlist-view) .mini-plus{
 left:clamp(12px,2.1vw,32px)!important;right:auto!important;
 min-height:43px!important;height:43px!important;min-width:80px!important;
 padding:8px 16px!important;background:#2b1b2c!important;
}
body.virt-900:is(.fp-album-view,.fp-library-navigation,.fp-playlist-view) .minileft{
 left:clamp(114px,10vw,158px)!important;
 width:calc(50% - 255px)!important;max-width:370px!important;
}
body.virt-900:is(.fp-album-view,.fp-library-navigation,.fp-playlist-view) .mini-plus-panel{
 position:fixed!important;left:0!important;right:0!important;
 top:auto!important;bottom:60px!important;
 width:100%!important;max-width:none!important;height:84px!important;min-height:84px!important;max-height:84px!important;
 box-sizing:border-box!important;display:none!important;align-items:center!important;
 justify-content:flex-start!important;
 padding:7px clamp(12px,2.1vw,32px)!important;margin:0!important;
 border:0!important;border-top:1px solid #3c303a!important;
 border-radius:0!important;background:#0c0d12!important;
 box-shadow:none!important;color:#f7e9ef!important;
 font:inherit!important;font-size:.83rem!important;z-index:139!important;
}
body.virt-900:is(.fp-album-view,.fp-library-navigation,.fp-playlist-view).virt-mini-plus-open .mini-plus-panel:not([hidden]){display:flex!important}
body.virt-900:is(.fp-album-view,.fp-library-navigation,.fp-playlist-view).virt-mini-plus-open .mini-plus{background:#421c2c!important;border-color:#c17a9c!important}
@media (min-width:900px) and (orientation:landscape){
 body.virt-900.fp-album-view.virt-mini-plus-open .wrap{
  height:calc(100dvh - 144px)!important;
 }
}
@media(max-width:760px){
 body.virt-900:is(.fp-album-view,.fp-library-navigation,.fp-playlist-view) .mini-plus{min-width:65px!important;padding:8px 11px!important}
 body.virt-900:is(.fp-album-view,.fp-library-navigation,.fp-playlist-view) .minileft{left:88px!important;width:calc(50% - 180px)!important}
}
/* 0.941 — Four symmetrical 72px bars in Lecture.
   Keep all existing controls at their current sizes for a functional fit check. */
body.virt-900.fp-album-view .virt-unified-nav{height:72px!important}
body.virt-900.fp-album-view .virt-unified-extra-row{
 top:72px!important;
}
body.virt-900.fp-album-view .virt-unified-extra-row:not([hidden]){
 height:72px!important;min-height:72px!important;max-height:72px!important;
}
body.virt-900:is(.fp-album-view,.fp-library-navigation,.fp-playlist-view) .miniplayer,
body.virt-900:is(.fp-album-view,.fp-library-navigation,.fp-playlist-view) .miniplayer.show{
 height:72px!important;min-height:72px!important;max-height:72px!important;
}
body.virt-900:is(.fp-album-view,.fp-library-navigation,.fp-playlist-view) .mini-plus-panel{
 bottom:72px!important;height:72px!important;
 min-height:72px!important;max-height:72px!important;
}
@media (min-width:900px) and (orientation:landscape){
 body.virt-900.fp-album-view .wrap{
  height:calc(100dvh - 72px)!important;padding-top:81px!important;padding-bottom:8px!important;
 }
 body.virt-900.fp-album-view.virt-unified-plus-open .wrap{padding-top:153px!important}
 body.virt-900.fp-album-view.virt-mini-plus-open .wrap{height:calc(100dvh - 144px)!important}
}
/* 0.942 — Delimit the contextual strips and allow only one open in Lecture. */
body.virt-900.fp-album-view .virt-unified-extra-row:not([hidden]){
 border-top:1px solid #3c303a!important;
}
body.virt-900:is(.fp-album-view,.fp-library-navigation,.fp-playlist-view) .mini-plus-panel:not([hidden]){
 border-bottom:1px solid #3c303a!important;
}
/* 0.943 — Four playback controls migrate to the lower contextual row.
   The upper contextual row retains technical information pending 0.944. */
body.virt-900:is(.fp-album-view,.fp-library-navigation,.fp-playlist-view) .mini-plus-panel:not([hidden]){
 gap:10px!important;justify-content:flex-start!important;
}
body.virt-900:is(.fp-album-view,.fp-library-navigation,.fp-playlist-view) .mini-plus-panel #virtPlayerActions{
 display:flex!important;align-items:center!important;gap:10px!important;flex:0 0 auto;
}
body.virt-900:is(.fp-album-view,.fp-library-navigation,.fp-playlist-view) .mini-plus-panel .virt-nav-separator{
 display:block!important;width:1px!important;height:28px!important;flex:0 0 1px!important;
 background:#71636d!important;margin:0 2px!important;
}
body.virt-900:is(.fp-album-view,.fp-library-navigation,.fp-playlist-view) #virtPlaybackModeSwitch{
 display:inline-flex!important;align-items:center!important;justify-content:center!important;
 min-height:37px!important;min-width:90px!important;padding:8px 14px!important;
 border:1px solid #855270!important;border-radius:999px!important;
 background:#2b1b2c!important;color:#f7e9ef!important;font:inherit!important;
 font-size:.81rem!important;font-weight:650!important;white-space:nowrap!important;cursor:pointer;
}
body.virt-900:is(.fp-album-view,.fp-library-navigation,.fp-playlist-view) .mini-plus-panel #castAudioButton::after{
 content:attr(data-virt-label)!important;
}
body.virt-900.fp-album-view .mode-row:has(> .state){
 justify-content:flex-end!important;
}
/* 0.944 — Technical readouts migrate right, without a duplicate engine field. */
body.virt-900:is(.fp-album-view,.fp-library-navigation,.fp-playlist-view) .mini-plus-panel .virt-player-tech{
 display:flex!important;align-items:center!important;justify-content:flex-end!important;
 flex:1 1 auto!important;min-width:0!important;max-width:none!important;
 margin-left:auto!important;gap:clamp(10px,1.5vw,24px)!important;
 grid-template-columns:none!important;overflow:hidden!important;
}
body.virt-900:is(.fp-album-view,.fp-library-navigation,.fp-playlist-view) .mini-plus-panel .virt-player-tech>span{
 display:inline-flex!important;align-items:baseline!important;
 gap:4px!important;white-space:nowrap!important;font-variant-numeric:tabular-nums!important;
}
@media(max-width:1050px){
 body.virt-900:is(.fp-album-view,.fp-library-navigation,.fp-playlist-view) .mini-plus-panel .virt-player-tech{
  gap:8px!important;font-size:.7rem!important;flex-wrap:wrap!important;
 }
}
 
/* 0.949 — Larger centered cover, bounded by the *actual* remaining panel space.
   The 14px edge fade softens the artwork without affecting the VU meters. */
body.virt-900.fp-album-view .cover-nav-row:not(:has(.virt-discography-wall:not([hidden]))){
  justify-content:center!important;align-items:center!important;
}
body.virt-900.fp-album-view .cover-nav-row #playerVisualShell:not([hidden]){
  width:var(--virt-player-cover-size,min(43dvh,440px))!important;
  height:var(--virt-player-cover-size,min(43dvh,440px))!important;
  max-width:100%!important;max-height:100%!important;
  min-width:0!important;min-height:0!important;
  flex:0 0 auto!important;align-self:center!important;
  margin:auto!important;aspect-ratio:1!important;
}
body.virt-900.fp-album-view #playerVisualShell:not(.vu-on) #playerCover{
  -webkit-mask-image:linear-gradient(to right,transparent,#000 14px,#000 calc(100% - 14px),transparent),
    linear-gradient(to bottom,transparent,#000 14px,#000 calc(100% - 14px),transparent);
  -webkit-mask-composite:source-in;
  mask-image:linear-gradient(to right,transparent,#000 14px,#000 calc(100% - 14px),transparent),
    linear-gradient(to bottom,transparent,#000 14px,#000 calc(100% - 14px),transparent);
  mask-composite:intersect;
  filter:drop-shadow(0 0 12px var(--player-accent,#b07791));
}
/* 0.950 — Volume has a single permanent home in the upper toolbar. */
body.virt-900.fp-album-view .cover-nav-row > .mpf3-volume{display:none!important}

/* 0.951 — VU meters use the full available content panel, not a square
   artwork-sized subpanel. The 72px contextual bars reduce the flex row height
   automatically; neither the artwork nor Discographie layout is affected. */
body.virt-900.fp-album-view .cover-nav-row #playerVisualShell.vu-on:not([hidden]){
 width:calc(100% - 4px)!important;height:calc(100% - 4px)!important;
 max-width:100%!important;max-height:100%!important;
 aspect-ratio:auto!important;flex:1 1 auto!important;
 align-self:stretch!important;margin:2px auto!important;
}
body.virt-900.fp-album-view #playerVisualShell.vu-on .vu-view{
 width:100%!important;height:100%!important;aspect-ratio:auto!important;
 grid-template-rows:minmax(0,1fr) minmax(0,1fr)!important;
 gap:6px!important;padding:5px!important;
 border-radius:12px!important;
}
body.virt-900.fp-album-view #playerVisualShell.vu-on .vu-tech{display:none!important}
body.virt-900.fp-album-view #playerVisualShell.vu-on .vu-meter{border-radius:12px}
body.virt-900.fp-album-view .virt-player-actions #playerVisualToggle::after{content:"VU-mètres"!important}
body.virt-900.fp-album-view.virt-vu-mode .virt-player-actions #playerVisualToggle::after{content:"Pochette"!important}

/* 0.947 — Discographie: upper navigation and read-only panels. */
body.virt-900.fp-album-view #playerVisualShell[hidden]{display:none!important}

.virt-discography-button,.virt-discography-divider{display:none}
body.virt-900.fp-album-view .virt-discography-button{
 display:inline-flex;align-items:center;justify-content:center;flex:none;min-height:43px;
 padding:8px 16px;border:1px solid #855270;border-radius:999px;background:#2b1b2c;
 color:#f7e9ef;font:inherit;font-weight:650;white-space:nowrap;cursor:pointer;margin-left:auto
}
body.virt-900.fp-album-view .virt-discography-button[aria-pressed="true"]{background:#421c2c;border-color:#c17a9c}
body.virt-900.fp-album-view .virt-discography-divider{display:block}
body.virt-900.fp-album-view .virt-unified-lyrics{margin-left:0}
.virt-discography-tools[hidden],.virt-discography-wall[hidden],.virt-discography-aspect-menu[hidden]{display:none!important}
body.virt-900.fp-album-view .virt-discography-tools:not([hidden]){display:flex;align-items:center;gap:16px;position:relative}
body.virt-900.fp-album-view .virt-discography-tools button{
 border:1px solid #855270;border-radius:999px;background:#2b1b2c;color:#f7e9ef;
 font:inherit;font-size:.84rem;font-weight:600;padding:9px 17px;cursor:pointer;white-space:nowrap
}
body.virt-900.fp-album-view .virt-discography-aspect-menu:not([hidden]){
 display:flex;position:absolute;top:calc(100% + 9px);left:0;z-index:250;
 min-width:260px;flex-direction:column;gap:13px;padding:17px;
 border:1px solid #855270;border-radius:12px;background:#211923;box-shadow:0 12px 35px #000a
}
.virt-discography-aspect-menu label{display:flex;justify-content:space-between;align-items:center;gap:15px;white-space:nowrap}
.virt-discography-aspect-menu input{width:135px;accent-color:#b86b91}
body.virt-900.fp-album-view .virt-unified-extra-row:has(.virt-discography-tools:not([hidden])){justify-content:flex-start!important}
body.virt-900.fp-album-view .cover-nav-row:has(.virt-discography-wall:not([hidden])){min-height:0!important;align-items:stretch!important}
body.virt-900.fp-album-view .virt-discography-wall:not([hidden]){
 display:grid;grid-template-columns:repeat(auto-fill,minmax(min(100%,var(--disco-size,110px)),1fr));
 gap:13px;align-content:start;overflow:auto;overscroll-behavior:contain;
 flex:1 1 auto;min-height:0;max-height:100%;width:100%;padding:8px;
 scrollbar-gutter:stable;box-sizing:border-box
}
.virt-discography-album{
 display:flex;flex-direction:column;align-items:stretch;gap:6px;text-align:center;
 color:#f7e9ef;background:transparent;border:1px solid transparent;border-radius:9px;
 padding:6px;cursor:pointer;min-width:0;font:inherit
}
.virt-discography-album img{width:100%;aspect-ratio:1 / var(--disco-ratio,1.07);object-fit:cover;border-radius:7px}
.virt-discography-album span{font-size:.73rem;line-height:1.25;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}
.virt-discography-album.selected{border-color:#c17a9c;background:#ffffff0d}
.virt-discography-album:hover{background:#ffffff10}
.virt-discography-empty{padding:14px;color:#c7bac4}
.virt-discography-consult-title{font-size:1rem;font-weight:650;padding:8px 8px 14px;border-bottom:1px solid #ffffff24}
.virt-discography-disc{padding:15px 8px 7px;opacity:.6;font-size:.8rem}
.virt-discography-consult-track{display:grid;grid-template-columns:30px 1fr 55px;gap:8px;padding:10px 8px;border:0;border-bottom:1px solid #ffffff14;align-items:center;width:100%;background:transparent;color:inherit;text-align:left;font:inherit;cursor:pointer;border-radius:5px}
.virt-discography-consult-track:hover,.virt-discography-consult-track:focus-visible{background:#ffffff12;outline-color:#c17a9c}
.virt-discography-consult-track span:first-child,.virt-discography-consult-track span:last-child{opacity:.65;font-size:.82rem}
.virt-discography-consult-track span:last-child{text-align:right}
/* The top-left artist panel must not become a second source selector. */
body.virt-900.fp-album-view .head-identity #brand{pointer-events:none!important;cursor:default!important}
body.virt-900.fp-album-view .head-identity #quickSourceMenu{display:none!important}
/* Phone landscape: retain the normal text-and-chevron Plus control. */
@media (orientation:landscape) and (min-width:700px) and (max-height:600px) {
 body.virt-900.fp-album-view .virt-player-actions #qualityAudioButton::after{
  content:"Rendu"!important;
 }
 body.virt-900.fp-album-view .virt-player-actions #castAudioButton::after{
  content:"Cast"!important;
 }
}
/* 0.962 — Poco X8 Pro Max / compact landscape controller.
   Only the visual layout changes. Audio and UPnP actions are retained. */
@media (orientation:landscape) and (min-width:700px) and (max-height:600px) {
 body.virt-900.fp-album-view .wrap{
  padding:78px 12px 8px!important;max-width:none!important;width:100%!important;
  height:calc(100dvh - 72px)!important;display:flex!important;flex-direction:column!important;
  overflow:hidden!important;box-sizing:border-box!important;
 }
 body.virt-900.fp-album-view.virt-unified-plus-open .wrap{padding-top:150px!important}
 body.virt-900.fp-album-view.virt-mini-plus-open .wrap{height:calc(100dvh - 144px)!important}
 body.virt-900.fp-album-view .head,
 body.virt-900.fp-album-view.player-scroll-compact .head{
  display:grid!important;grid-template-columns:minmax(0,1fr) minmax(0,1fr)!important;
  gap:12px!important;height:40px!important;flex:0 0 40px!important;
  min-height:40px!important;margin:0 0 12px!important;
 }
 body.virt-900.fp-album-view .head-identity,
 body.virt-900.fp-album-view .head-album{
  display:flex!important;flex-direction:row!important;align-items:center!important;
  justify-content:center!important;gap:0!important;padding:3px 12px!important;
  min-width:0!important;min-height:0!important;height:40px!important;box-sizing:border-box!important;
  overflow:hidden!important;border-radius:11px!important;
  white-space:nowrap!important;text-overflow:ellipsis!important;
 }
 body.virt-900.fp-album-view .head-identity::before,
 body.virt-900.fp-album-view .head-album::before{display:none!important;content:none!important}
 /* The artist name is stored in #brand; #crumb is deliberately empty in Lecture. */
 body.virt-900.fp-album-view .head-identity #brand{
  display:block!important;min-width:0!important;max-width:100%!important;
  margin:0!important;padding:0!important;background:none!important;border:0!important;
  font-size:clamp(13px,1.45vw,18px)!important;line-height:1.2!important;
  font-weight:650!important;white-space:nowrap!important;overflow:hidden!important;
  text-overflow:ellipsis!important;text-align:center!important;
 }
 body.virt-900.fp-album-view .head-identity .crumb{display:none!important}
 body.virt-900.fp-album-view .head-album{
  font-size:clamp(13px,1.45vw,18px)!important;line-height:1.2!important;
 }
 body.virt-900.fp-album-view .player-layout{
  grid-template-columns:minmax(0,1fr) minmax(0,1fr)!important;
  gap:12px!important;min-height:0!important;flex:1 1 auto!important;
 }
 body.virt-900.fp-album-view .player-layout>.left,
 body.virt-900.fp-album-view .player-layout>.side{
  padding:7px 10px!important;border-radius:12px!important;min-height:0!important;
 }
 body.virt-900.fp-album-view .mode-row{margin-bottom:3px!important}
 body.virt-900.fp-album-view .cover-nav-row #playerVisualShell:not(.vu-on):not([hidden]){
  width:min(100%,calc(100dvh - 245px))!important;
  height:min(100%,calc(100dvh - 245px))!important;
 }
 /* Both existing meters occupy equal halves of the entire two-panel area. */
 body.virt-900.fp-album-view.virt-vu-mode .player-layout>.left{
  grid-column:1 / -1!important;
 }
 body.virt-900.fp-album-view.virt-vu-mode .player-layout>.side{display:none!important}
 body.virt-900.fp-album-view.virt-vu-mode .mode-row{display:none!important}
 body.virt-900.fp-album-view.virt-vu-mode .cover-nav-row{width:100%!important;height:100%!important}
 body.virt-900.fp-album-view.virt-vu-mode #playerVisualShell.vu-on:not([hidden]){
  width:100%!important;height:100%!important;max-height:100%!important;
  flex:1 1 auto!important;margin:0!important;
 }
 body.virt-900.fp-album-view.virt-vu-mode #playerVisualShell.vu-on .vu-view{
  display:grid!important;grid-template-columns:minmax(0,1fr) minmax(0,1fr)!important;
  grid-template-rows:minmax(0,1fr)!important;gap:12px!important;
  padding:6px!important;align-items:stretch!important;
 }
 body.virt-900.fp-album-view.virt-vu-mode #playerVisualShell.vu-on .vu-meter{
  min-width:0!important;min-height:0!important;
 }
 body.virt-900.fp-album-view.virt-vu-mode #playerVisualShell.vu-on .vu-tech{display:none!important}
 body.virt-900.fp-album-view .mini-plus-panel{gap:7px!important}
 body.virt-900.fp-album-view .mini-plus-panel #virtPlaybackModeSwitch,
 body.virt-900.fp-album-view .mini-plus-panel .virt-player-actions button{
  border-radius:999px!important;padding:7px 11px!important;
  min-width:0!important;min-height:36px!important;white-space:nowrap!important;
 }
 body.virt-900.fp-album-view .mini-plus-panel #virtPlayerActions{gap:8px!important}
 body.virt-900.fp-album-view .mini-plus-panel .virt-player-tech{
  margin-left:auto!important;justify-content:flex-end!important;font-size:.7rem!important;
 }
}
/* 0.963-1 — matching upper/lower Plus pills; maintain exact 72 CSS px transport. */
@media (orientation:landscape) and (min-width:700px) and (max-height:600px) {
 body.virt-900:is(.fp-album-view,.fp-library-navigation,.fp-playlist-view) .miniplayer,
 body.virt-900:is(.fp-album-view,.fp-library-navigation,.fp-playlist-view) .miniplayer.show{
  height:72px!important;min-height:72px!important;max-height:72px!important;
  box-sizing:border-box!important;padding-top:0!important;padding-bottom:0!important;
  bottom:0!important;top:auto!important;margin:0!important;
 }
 body.virt-900:is(.fp-album-view,.fp-library-navigation,.fp-playlist-view) #miniPlus{
  display:inline-flex!important;align-items:center!important;justify-content:center!important;
  gap:5px!important;box-sizing:border-box!important;
  height:43px!important;min-height:43px!important;min-width:0!important;
  padding:8px 16px!important;border:1px solid #855270!important;
  border-radius:999px!important;background:#2b1b2c!important;
  color:#f7e9ef!important;font:inherit!important;font-weight:650!important;
  font-size:inherit!important;line-height:1!important;white-space:nowrap!important;
 }
 body.virt-900:is(.fp-album-view,.fp-library-navigation,.fp-playlist-view) #miniPlus::after{content:none!important}
 body.virt-900:is(.fp-album-view,.fp-library-navigation,.fp-playlist-view) #miniPlus .virt-unified-plus-chevron{
  display:inline-block!important;font-size:.85em!important;line-height:1!important;
  margin-left:0!important;transform:none!important;
 }
 body.virt-900:is(.fp-album-view,.fp-library-navigation,.fp-playlist-view) #miniPlus[aria-expanded="true"]{
  background:#421c2c!important;border-color:#c17a9c!important;
 }
}

/* 0.964 — Stage 1 portrait: shared top bar and a dedicated Plus tools row.
   Landscape and audio player styling are deliberately not changed. */
@media (orientation:portrait) and (max-width:700px) {
 body.virt-900:is(.fp-library-navigation,.fp-album-view) .virt-unified-nav{
  height:72px!important;min-height:72px!important;max-height:72px!important;
  padding:0 8px!important;gap:3px!important;justify-content:space-between!important;
 }
 body.virt-900:is(.fp-library-navigation,.fp-album-view) .virt-unified-brand{
  gap:2px!important;min-width:0!important;padding:0!important;flex:0 0 auto!important;
 }
 body.virt-900:is(.fp-library-navigation,.fp-album-view) .virt-unified-logo{
  width:24px!important;height:32px!important;
 }
 body.virt-900:is(.fp-library-navigation,.fp-album-view) .virt-unified-logo svg{width:27px!important;height:27px!important}
 body.virt-900:is(.fp-library-navigation,.fp-album-view) .virt-unified-word{
  font-size:clamp(12px,3.4vw,16px)!important;letter-spacing:-.035em!important;
 }
 body.virt-900:is(.fp-library-navigation,.fp-album-view) .virt-unified-chevron{font-size:11px!important;margin-left:1px!important}
 body.virt-900:is(.fp-library-navigation,.fp-album-view) .virt-unified-nav>.virt-nav-separator{display:none!important}
 body.virt-900:is(.fp-library-navigation,.fp-album-view) .virt-nav-pill{
  margin:0!important;max-width:none!important;flex:0 1 auto!important;
 }
 body.virt-900:is(.fp-library-navigation,.fp-album-view) .virt-nav-pill button{
  padding:7px 6px!important;font-size:clamp(10px,2.7vw,12px)!important;
  min-height:36px!important;white-space:nowrap!important;
 }
 body.virt-900:is(.fp-library-navigation,.fp-album-view) .virt-unified-settings,
 body.virt-900:is(.fp-library-navigation,.fp-album-view) .virt-unified-search{
  width:34px!important;height:34px!important;min-width:34px!important;flex:0 0 34px!important;
 }
 body.virt-900:is(.fp-library-navigation,.fp-album-view) .virt-unified-settings svg,
 body.virt-900:is(.fp-library-navigation,.fp-album-view) .virt-unified-search svg{width:19px!important;height:19px!important}
 body.virt-900:is(.fp-library-navigation,.fp-album-view) .virt-unified-plus{
  display:inline-flex!important;min-height:36px!important;
  padding:7px 9px!important;font-size:12px!important;margin-left:auto!important;
 }
 body.virt-900:is(.fp-library-navigation,.fp-album-view) .virt-unified-volume,
 body.virt-900.fp-album-view #virtDiscographyButton,
 body.virt-900.fp-album-view .virt-unified-lyrics,
 body.virt-900.fp-album-view .virt-unified-lyrics-divider,
 body.virt-900.fp-album-view .virt-discography-divider{display:none!important}
 body.virt-900.fp-library-navigation .virt-unified-extra-row{
  top:72px!important;height:72px!important;min-height:72px!important;
  max-height:72px!important;padding:0 8px!important;overflow:visible!important;
 }
 body.virt-900.fp-library-navigation .virt-unified-extra-row:not([hidden]){
  display:flex!important;align-items:center!important;justify-content:space-between!important;
 }
 body.virt-900.fp-library-navigation .virt-unified-extra-row>:not(#virtPortraitTools){display:none!important}
 body.virt-900.fp-library-navigation #virtPortraitTools{
  display:flex!important;align-items:center!important;justify-content:space-between!important;
  gap:5px!important;min-width:0!important;width:100%!important;
 }
 body.virt-900.fp-library-navigation #virtPortraitTools .virt-unified-aspect{
  display:block!important;position:relative!important;margin:0!important;
 }
 body.virt-900.fp-library-navigation #virtPortraitTools .virt-unified-aspect-trigger,
 body.virt-900.fp-library-navigation #virtPortraitTools .virt-unified-genres,
 body.virt-900.fp-library-navigation #virtPortraitTools .virt-portrait-filters{
  display:inline-flex!important;min-height:36px!important;padding:7px 7px!important;
  border:1px solid #855270!important;border-radius:999px!important;
  background:#2b1b2c!important;color:#f7e9ef!important;
  font:inherit!important;font-size:clamp(10px,2.8vw,12px)!important;
  font-weight:650!important;white-space:nowrap!important;
 }
 body.virt-900.fp-library-navigation #virtPortraitTools .virt-unified-sort{
  display:inline-flex!important;min-height:36px!important;
  font-size:clamp(10px,2.8vw,12px)!important;min-width:0!important;
 }
 body.virt-900.fp-library-navigation #virtPortraitTools .virt-unified-sort-reverse{
  min-width:23px!important;width:23px!important;min-height:34px!important;padding:0 4px!important;
 }
 body.virt-900.fp-library-navigation #virtPortraitTools .virt-unified-sort-label{padding:0 5px!important}
 body.virt-900.fp-library-navigation #virtPortraitTools .virt-unified-sort-mode{
  min-width:38px!important;min-height:34px!important;padding:0 5px!important;font-size:10px!important;
 }
 body.virt-900.fp-library-navigation #virtPortraitTools .virt-portrait-divider{
  display:block!important;width:1px!important;min-width:1px!important;height:26px!important;
  background:#71636d!important;margin:0 2px!important;
 }
 body.virt-900.fp-library-navigation .wrap{padding-top:80px!important}
 body.virt-900.fp-library-navigation.virt-unified-plus-open .wrap{padding-top:152px!important}
 body.virt-900.fp-library-navigation .miniplayer,
 body.virt-900.fp-library-navigation .miniplayer.show{
  bottom:0!important;left:0!important;right:0!important;
  height:72px!important;min-height:72px!important;max-height:72px!important;
  box-sizing:border-box!important;
 }
}
/* 0.964-1 — Center the Aspect controls within the visible phone viewport. */
@media (orientation:portrait) and (max-width:700px){
 body.virt-900.fp-library-navigation #virtPortraitTools .virt-unified-aspect-panel:not([hidden]){
  position:fixed!important;top:152px!important;left:50vw!important;right:auto!important;
  transform:translateX(-50%)!important;width:calc(100vw - 32px)!important;
  max-width:340px!important;min-width:0!important;box-sizing:border-box!important;
  padding:16px 18px!important;max-height:calc(100dvh - 240px)!important;
  overflow-y:auto!important;overflow-x:hidden!important;z-index:200!important;
 }
 body.virt-900.fp-library-navigation #virtPortraitTools .virt-unified-aspect-panel input[type="range"]{
  display:block!important;width:100%!important;min-width:0!important;box-sizing:border-box!important;
 }
}

/* 0.965 - Dedicated phone-portrait Album consultation, without changing audio engines. */
@media (max-width:700px) and (orientation:portrait){
 .virt965-album{padding:8px 3px 112px;min-width:0}
 .virt965-discography{display:inline-flex;align-items:center;border:1px solid #555a62;border-radius:999px;background:#23262b;color:#fff;font:inherit;font-size:.82rem;padding:8px 13px;margin:0 0 13px}
 .virt965-summary{display:grid;grid-template-columns:minmax(0,1fr) min(36vw,145px);gap:13px;align-items:stretch}
 .virt965-albumdetails{display:flex;flex-direction:column;justify-content:space-between;min-width:0}
 .virt965-label{font-size:.68rem;color:#aab0ba;letter-spacing:.06em;margin:0 0 3px}
 .virt965-artist,.virt965-title{font-size:1rem;font-weight:700;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;margin-bottom:9px}
 .virt965-title{font-size:.93rem}
 .virt965-cover{width:100%;aspect-ratio:1;object-fit:cover;border-radius:12px}
 .virt965-actions{display:flex;gap:7px;align-items:center;flex-wrap:wrap}
 .virt965-actions .btn{min-width:0;padding:7px 10px;font-size:.78rem}
 .virt965-actions .btn.on{border-color:var(--accent);box-shadow:inset 0 0 0 1px var(--accent)}
 .virt965-separator{height:1px;background:#4a4d54;margin:15px 0 10px}
 .virt965-trackhead{display:flex;align-items:center;justify-content:space-between;margin:0 0 7px}
 .virt965-trackhead .btn{font-size:.78rem;padding:8px 12px}
 .virt965-tracks{display:flex;flex-direction:column;gap:0;min-width:0}
 .virt965-track{border:0;border-bottom:1px solid #2e3138;background:transparent;color:inherit;display:grid;grid-template-columns:26px minmax(0,1fr) 55px;gap:9px;text-align:left;align-items:center;min-height:47px;padding:8px 3px;font:inherit;width:100%}
 .virt965-track:active{background:#ffffff12}
 .virt965-num,.virt965-duration{font-size:.76rem;opacity:.65}
 .virt965-duration{text-align:right;font-variant-numeric:tabular-nums}
 .virt965-tracktitle{font-size:.88rem;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
 .virt965-disc{font-size:.78rem;font-weight:700;opacity:.75;padding:12px 3px 4px}
}

/* 0.965-2: portrait phone album and playback, fixed header action, no duplicate bottom bar. */
@media(max-width:700px) and (orientation:portrait){
 body.virt9651-preview .virt965-discography{display:none!important}
 body.virt9651-preview #virtDiscographyButton,
 body.virt9651-phone #virtDiscographyButton{display:inline-flex!important;align-items:center;justify-content:center;padding:6px 9px!important;min-height:30px!important;font-size:.72rem!important;white-space:nowrap}
 body.virt9651-preview #virtUnifiedNav,
 body.virt9651-phone #virtUnifiedNav{display:flex!important}
 body.virt9651-phone .wrap{padding-bottom:0!important}
 body.virt9651-phone .player-layout,
 body.virt9651-phone .mobile-player-topnav{display:none!important}
 body.virt9651-phone .virt9651-player{display:flex;flex-direction:column;gap:10px;padding:12px 6px 22px;min-height:0}
 body.virt9651-phone .virt9651-ident{text-align:center;flex:none}
 body.virt9651-phone .virt9651-artist{font-size:1.18rem;font-weight:800;line-height:1.2}
 body.virt9651-phone .virt9651-album{font-size:.96rem;font-weight:650;opacity:.8;margin-top:4px}
 body.virt9651-phone .virt9651-central{width:100%;height:min(43dvh,calc(100vw - 32px));min-height:150px;display:flex;align-items:center;justify-content:center;overflow:hidden;position:relative}
 body.virt9651-phone .virt9651-central #playerVisualShell{width:min(100%,43dvh)!important;max-width:none!important;height:auto!important;aspect-ratio:1!important;min-height:0!important;margin:auto!important;position:relative!important}
 body.virt9651-phone .virt9651-central #playerVisualShell[hidden],
 body.virt9651-phone .virt9651-central #virtDiscographyWall[hidden],
 body.virt9651-phone .virt9651-central #sidepanel[hidden]{display:none!important}
 body.virt9651-phone .virt9651-central .cover{width:100%;height:100%;object-fit:contain}
 body.virt9651-phone .virt9651-central #sidepanel{display:block!important;position:static!important;width:100%!important;height:100%!important;max-height:none!important;overflow-y:auto!important;min-width:0!important;margin:0!important;padding:8px!important;border:0!important}
 body.virt9651-phone .virt9651-central #virtDiscographyWall{display:block!important;position:static!important;width:100%!important;height:100%!important;overflow-y:auto!important;padding:4px!important}
 body.virt9651-phone .virt9651-track{text-align:center;font-size:.88rem;font-weight:650;min-height:20px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
 body.virt9651-phone .virt9651-transport{display:flex;justify-content:space-evenly;align-items:center;flex:none}
 body.virt9651-phone .virt9651-transport button{border:0;background:transparent;color:inherit;font-size:1.55rem;min-width:52px;min-height:43px}
 body.virt9651-phone .virt9651-transport #virt9651PlayPause{font-size:1.8rem}
 body.virt9651-phone .virt9651-tech{text-align:center;opacity:.7;font-size:.72rem;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;min-height:15px}
 body.virt9651-phone .virt9651-volume{display:flex;justify-content:center;min-height:26px}
 body.virt9651-phone .virt9651-volume[hidden]{display:none!important}
 body.virt9651-phone .virt9651-volume #mpf3-volume{display:flex!important;width:min(90%,350px);align-items:center;gap:9px}
 body.virt9651-phone .virt9651-modes{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:7px}
 body.virt9651-phone .virt9651-modes button{background:#25272c;color:inherit;border:1px solid #575c64;border-radius:11px;padding:10px 3px;font:650 .78rem system-ui;min-height:42px}
 body.virt9651-phone .virt9651-modes button.on{border-color:var(--accent);background:color-mix(in srgb,var(--accent) 22%,#25272c)}
 body.virt9651-phone .virt9651-modes button:disabled{opacity:.4}
 body.virt9651-phone .virt9651-discotitle{text-align:center;font-weight:700;margin:4px 0 8px}
 body.virt9651-phone .virt9651-discogrid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:9px}
 body.virt9651-phone .virt9651-discocard{border:0;background:transparent;color:inherit;padding:0;font:inherit;font-size:.69rem;min-width:0;text-align:center}
 body.virt9651-phone .virt9651-discocard img{width:100%;aspect-ratio:1;object-fit:cover;border-radius:8px}
 body.virt9651-phone .virt9651-discocard span{display:block;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
}
/* 0.965-3 — scoped phone portrait presentation. No audio-engine changes. */
@media(max-width:700px) and (orientation:portrait){
 body.virt9651-phone .wrap{height:100dvh!important;min-height:0!important;padding:82px 10px 12px!important;overflow-y:auto!important;overflow-x:hidden!important;box-sizing:border-box!important}
 body.virt9651-phone #content{min-height:0!important;overflow:visible!important}
 body.virt9651-phone .virt9651-player{gap:clamp(5px,1dvh,9px);padding:8px 8px 14px;min-height:0}
 body.virt9651-phone .virt9651-ident{display:grid;gap:4px;padding:4px 2px;text-align:center}
 body.virt9651-phone .virt9651-artist,body.virt9651-phone .virt9651-album{display:flex;align-items:center;justify-content:center;gap:8px;white-space:normal;overflow-wrap:anywhere;text-align:center;margin:0;line-height:1.17}
 body.virt9651-phone .virt9651-artist{font-size:clamp(1.18rem,5vw,1.55rem);font-weight:800}
 body.virt9651-phone .virt9651-album{font-size:clamp(1rem,4.1vw,1.27rem);font-weight:700;opacity:.92}
 body.virt9651-phone .virt9651-artist::before,body.virt9651-phone .virt9651-artist::after,body.virt9651-phone .virt9651-album::before,body.virt9651-phone .virt9651-album::after{content:"";height:1px;flex:1 1 12px;min-width:8px;max-width:45px;background:linear-gradient(90deg,transparent,#a06a8c)}
 body.virt9651-phone .virt9651-artist::after,body.virt9651-phone .virt9651-album::after{transform:rotate(180deg)}
 body.virt9651-phone .virt9651-central{height:min(40dvh,calc(100vw - 30px));min-height:130px}
 body.virt9651-phone .virt9651-central #playerVisualShell{width:min(100%,40dvh)!important}
 body.virt9651-phone .virt9651-track{font-size:clamp(1rem,4.2vw,1.25rem);font-weight:700;min-height:26px;line-height:1.3}
 body.virt9651-phone .virt9651-track .virt9652-scroller{display:inline-block;white-space:nowrap}
 body.virt9651-phone .virt9651-track.virt9652-long .virt9652-scroller{animation:virt9652-marquee 13s ease-in-out 2s infinite alternate}
 @keyframes virt9652-marquee{from{transform:translateX(0)}to{transform:translateX(calc(100vw - 100% - 24px))}}
 body.virt9651-phone .virt9651-volume{order:4;width:100%}
 body.virt9651-phone .virt9651-transport{order:5;display:flex!important;width:min(92%,350px)!important;max-width:100%;margin:0 auto!important;gap:8px;justify-content:space-between!important}
 body.virt9651-phone .virt9651-transport button{display:grid;place-items:center;border:1px solid #875979;background:#2b202d;border-radius:50%;height:clamp(43px,12vw,54px);width:clamp(43px,12vw,54px);min-width:0;min-height:0;box-shadow:inset 0 1px 1px #ffffff1a;font-size:1.25rem}
 body.virt9651-phone .virt9651-transport #virt9651PlayPause{font-size:1.5rem}
 body.virt9651-phone .virt9651-transport #virt9651PlayPause.on{border-color:var(--accent);background:color-mix(in srgb,var(--accent) 30%,#2b202d)}
 body.virt9651-phone .virt9651-modes{order:6;display:grid!important;grid-template-columns:repeat(4,minmax(0,1fr))!important;gap:4px!important;width:100%!important;min-width:0!important;align-items:stretch}
 body.virt9651-phone .virt9651-modes button{box-sizing:border-box!important;min-width:0!important;width:100%!important;white-space:nowrap!important;overflow:hidden!important;text-overflow:ellipsis!important;border-radius:999px!important;min-height:40px!important;padding:8px 2px!important;font-size:clamp(.61rem,2.45vw,.76rem)!important}
 body.virt9651-phone .virt9651-modes button.on{border-color:var(--accent)!important;background:color-mix(in srgb,var(--accent) 22%,#25272c)!important}
 body.virt9651-phone .virt9651-modes button:disabled{opacity:.4}
 body.virt9651-phone .virt9652-progress{order:7;border:1px solid #825875;border-radius:999px;padding:10px 14px;background:#271d2a;display:grid;gap:7px}
 body.virt9651-phone .virt9652-track{height:9px;width:100%;border-radius:999px;background:#554050;overflow:hidden;cursor:pointer}
 body.virt9651-phone .virt9652-fill{display:block;height:100%;width:0;background:var(--accent,#b9799e);border-radius:999px;pointer-events:none}
 body.virt9651-phone .virt9652-times{display:flex;justify-content:space-between;gap:8px;font-size:.77rem;font-variant-numeric:tabular-nums}
 body.virt9651-phone .virt9651-ident{order:0}
 body.virt9651-phone .virt9651-central{order:1}
 body.virt9651-phone .virt9651-track{order:2}
 body.virt9651-phone .virt9651-tech{display:none!important}
 body.virt9651-phone .virt9651-central.virt9652-slide-left{animation:virt9652-left .24s ease-out}
 body.virt9651-phone .virt9651-central.virt9652-slide-right{animation:virt9652-right .24s ease-out}
 @keyframes virt9652-left{from{opacity:.25;transform:translateX(32px)}to{opacity:1;transform:none}}
 @keyframes virt9652-right{from{opacity:.25;transform:translateX(-32px)}to{opacity:1;transform:none}}
 
}

@media(max-width:700px) and (orientation:portrait) and (prefers-reduced-motion:reduce){body.virt9651-phone .virt9651-central,body.virt9651-phone .virt9652-scroller{animation:none!important}}

@media(max-width:700px) and (orientation:portrait){
 body.virt9651-phone .virt9651-player.virt9653-navigate-right{animation:virt9653-out-right .17s ease-in both}
 @keyframes virt9653-out-right{from{transform:translateX(0);opacity:1}to{transform:translateX(36px);opacity:.2}}
}

/* 0.965-4 — Lecture portrait: one identity, no legacy controls, full-pill progress. */
@media(max-width:700px) and (orientation:portrait){
 body.virt9651-phone .wrap>.head{display:none!important;height:0!important;min-height:0!important;margin:0!important;padding:0!important}
 body.virt9651-phone #bottomnav,
 body.virt9651-phone .mobile-player-topnav,
 body.virt9651-phone .mobile-cover-controls,
 body.virt9651-phone .mobile-mode-choices,
 body.virt9651-phone .mobile-side-choices{display:none!important}
 body.virt9651-phone .wrap{padding-top:82px!important}
 body.virt9651-phone .virt9651-ident{display:grid!important;gap:6px!important;margin:0!important;padding:4px 2px 8px!important;position:relative;z-index:1}
 body.virt9651-phone .virt9651-artist,
 body.virt9651-phone .virt9651-album{display:flex!important;align-items:center!important;justify-content:center!important;gap:10px!important;max-width:100%;white-space:normal!important;overflow-wrap:anywhere;text-align:center!important;flex-wrap:nowrap;line-height:1.2}
 body.virt9651-phone .virt9651-artist{font-size:clamp(1.2rem,5vw,1.55rem)!important;font-weight:800}
 body.virt9651-phone .virt9651-album{font-size:clamp(1.02rem,4vw,1.24rem)!important;font-weight:700}
 body.virt9651-phone .virt9651-artist::before,
 body.virt9651-phone .virt9651-artist::after,
 body.virt9651-phone .virt9651-album::before,
 body.virt9651-phone .virt9651-album::after{content:""!important;display:block!important;flex:0 1 45px;min-width:12px;height:1px;background:linear-gradient(to right,transparent,#ad7597)!important}
 body.virt9651-phone .virt9651-artist::after,
 body.virt9651-phone .virt9651-album::after{transform:rotate(180deg)}
 body.virt9651-phone .virt9652-progress{
  position:relative!important;display:flex!important;align-items:center!important;justify-content:space-between!important;
  box-sizing:border-box!important;height:70px!important;min-height:70px!important;max-height:70px!important;
  border:1px solid #825875!important;border-radius:999px!important;
  background:#271d2a!important;overflow:hidden!important;padding:0 19px!important;
  cursor:pointer;isolation:isolate;user-select:none;
 }
 body.virt9651-phone #virt9652Fill{
  position:absolute!important;display:block!important;left:0!important;top:0!important;bottom:0!important;
  height:100%!important;width:0;border-radius:0!important;
  background:color-mix(in srgb,var(--accent,#af3354) 72%,#271d2a)!important;
  pointer-events:none!important;z-index:0!important;transition:width .2s linear;
 }
 body.virt9651-phone .virt9652-times{
  position:relative!important;z-index:1!important;display:flex!important;
  align-items:center!important;justify-content:space-between!important;width:100%!important;
  gap:12px!important;color:#fff!important;font-size:clamp(.82rem,3vw,.96rem)!important;
  line-height:1.2!important;font-weight:650;text-shadow:0 1px 2px #0009;
 }
 body.virt9651-phone .virt9654-right-times{display:flex!important;flex-direction:column!important;text-align:right!important;gap:3px!important}
 body.virt9651-phone .virt9654-right-times span{display:block}
}

/* 0.965-5 — Phone portrait content follows the real header state.
   Closed: fixed 72px navbar. Open: a second 72px contextual row.
   These selectors override the historical Plus padding without a fake top margin. */
@media(max-width:700px) and (orientation:portrait){
 body.virt-900.fp-album-view.virt9651-phone .wrap{
  height:100dvh!important;min-height:100dvh!important;
  display:block!important;overflow-y:auto!important;overflow-x:hidden!important;
  padding:84px 10px 18px!important;box-sizing:border-box!important;
  scroll-padding-top:84px!important;
 }
 body.virt-900.fp-album-view.virt9651-phone.virt-unified-plus-open .wrap{
  padding-top:156px!important;scroll-padding-top:156px!important;
 }
 body.virt-900.fp-album-view.virt9651-phone #content{
  display:block!important;flex:none!important;height:auto!important;min-height:0!important;
  overflow:visible!important;
 }
 body.virt-900.fp-album-view.virt9651-phone .virt9651-player{
  display:flex!important;flex-direction:column!important;flex:none!important;
  height:auto!important;min-height:0!important;
  margin-top:0!important;padding-top:10px!important;
 }
 body.virt-900.fp-album-view.virt9651-phone .virt9651-ident{
  display:grid!important;flex:none!important;order:0!important;position:relative!important;
  visibility:visible!important;opacity:1!important;
  margin:0!important;padding:4px 2px 8px!important;
 }
 body.virt-900.fp-album-view.virt9651-phone .virt9651-artist,
 body.virt-900.fp-album-view.virt9651-phone .virt9651-album{
  visibility:visible!important;opacity:1!important;max-height:none!important;
 }
}

/* 0.965-6 — Portrait finishing: a quiet, spacious vertical rhythm.
   Preserve the cover size, playback actions and the progress capsule. */
@media(max-width:700px) and (orientation:portrait){
 body.virt-900.fp-album-view.virt9651-phone #content>.mobile-player-topnav{
  display:none!important;
 }
 body.virt-900.fp-album-view.virt9651-phone .virt9651-player{
  min-height:calc(100dvh - 102px)!important;
  justify-content:space-between!important;
  row-gap:clamp(10px,1.3dvh,20px)!important;
  padding-bottom:clamp(12px,2dvh,26px)!important;
  box-sizing:border-box!important;
 }
 body.virt-900.fp-album-view.virt9651-phone .virt9651-ident{
  row-gap:clamp(6px,.8dvh,12px)!important;
  padding-bottom:clamp(8px,1dvh,14px)!important;
 }
 body.virt-900.fp-album-view.virt9651-phone .virt9651-track{
  margin:0!important;padding:0 6px!important;
 }
 body.virt-900.fp-album-view.virt9651-phone .virt9651-transport{
  padding:clamp(5px,.7dvh,10px) 0!important;
 }
 body.virt-900.fp-album-view.virt9651-phone .virt9651-modes{
  gap:6px!important;padding:clamp(3px,.5dvh,8px) 0!important;
 }
 body.virt-900.fp-album-view.virt9651-phone .virt9652-progress{flex-shrink:0!important}
}

/* 0.965-7 — Two coordinated portrait layouts.
   The album identity and the artwork keep their dimensions and follow the
   expanded upper strip. Only the free space BETWEEN the lower controls shrinks.
   Anchor the time pill to the bottom in either state, with scrolling as a
   fallback on unusually short displays rather than shrinking the cover. */
@media(max-width:700px) and (orientation:portrait){
 body.virt-900.fp-album-view.virt9651-phone .virt9651-player{
  height:calc(100dvh - 102px)!important;
  min-height:0!important;
  justify-content:space-between!important;
 }
 body.virt-900.fp-album-view.virt9651-phone.virt-unified-plus-open .virt9651-player{
  height:calc(100dvh - 174px)!important;
  min-height:0!important;
  row-gap:0!important;
 }
 body.virt-900.fp-album-view.virt9651-phone .virt9651-ident,
 body.virt-900.fp-album-view.virt9651-phone .virt9651-central,
 body.virt-900.fp-album-view.virt9651-phone .virt9651-track,
 body.virt-900.fp-album-view.virt9651-phone .virt9651-volume,
 body.virt-900.fp-album-view.virt9651-phone .virt9651-transport,
 body.virt-900.fp-album-view.virt9651-phone .virt9651-modes,
 body.virt-900.fp-album-view.virt9651-phone .virt9652-progress{
  flex-shrink:0!important;
 }
 body.virt-900.fp-album-view.virt9651-phone.virt-unified-plus-open .virt9651-transport{
  padding:0!important;
 }
 body.virt-900.fp-album-view.virt9651-phone.virt-unified-plus-open .virt9651-modes{
  padding:0!important;
 }
}

/* 0.965-8 — Artist name is the discography control in phone portrait.
   Keep the validated 0.965-7 layout untouched; only the artist's tiny
   decorative marks turn into downward chevrons. */
@media(max-width:700px) and (orientation:portrait){
 body.virt-900.fp-album-view.virt9651-phone #virtDiscographyButton{
  display:none!important;
 }
 body.virt-900.fp-album-view.virt9651-phone button.virt9651-artist{
  appearance:none!important;-webkit-appearance:none!important;
  background:transparent!important;border:0!important;border-radius:0!important;
  box-shadow:none!important;color:inherit!important;font-family:inherit!important;
  font-size:clamp(1.2rem,5vw,1.55rem)!important;font-weight:800!important;
  width:100%!important;min-width:0!important;cursor:pointer!important;
  padding:0!important;margin:0!important;text-align:center!important;
 }
 body.virt-900.fp-album-view.virt9651-phone button.virt9651-artist::before,
 body.virt-900.fp-album-view.virt9651-phone button.virt9651-artist::after{
  content:""!important;display:block!important;
  width:9px!important;height:9px!important;min-width:9px!important;
  flex:0 0 9px!important;
  background:none!important;
  border:0!important;border-right:2px solid #ad7597!important;
  border-bottom:2px solid #ad7597!important;
  transform:translateY(-2px) rotate(45deg)!important;
 }
 body.virt-900.fp-album-view.virt9651-phone button.virt9651-artist:focus-visible{
  outline:2px solid #ad7597!important;outline-offset:4px!important;
  border-radius:5px!important;
 }
}

/* 0.965-9 — Album sorting in the expanded upper strip, only for the phone discography. */
@media(max-width:700px) and (orientation:portrait){
 body.virt-900.fp-album-view.virt9651-phone .virt-unified-extra-row:not([hidden]){
  justify-content:space-between!important;gap:7px!important;
 }
 body.virt-900.fp-album-view.virt9651-phone .virt9659-discosort{
  display:inline-flex;align-items:stretch;flex:none;min-height:36px;
  border:1px solid #855270;border-radius:999px;overflow:hidden;
  background:#2b1b2c;color:#f7e9ef;font-size:12px;font-weight:650;
 }
 body.virt-900.fp-album-view.virt9651-phone .virt9659-discosort[hidden]{display:none!important}
 body.virt-900.fp-album-view.virt9651-phone .virt9659-discosort>span{
  display:flex;align-items:center;padding:0 10px;
 }
 body.virt-900.fp-album-view.virt9651-phone .virt9659-discosort>button{
  background:transparent;color:inherit;border:0;border-left:1px solid #68445a;
  font:inherit;padding:0 10px;min-height:34px;cursor:pointer;
 }
}

/* 0.965-9 WIP — While viewing the portrait discography the expanded
   contextual row is dedicated entirely to its centered Alpha/Chrono capsule. */
@media(max-width:700px) and (orientation:portrait){
 body.virt-900.fp-album-view.virt9651-phone.virt9659-discography-active
 #virtUnifiedExtraRow:not([hidden]){
  justify-content:center!important;
  align-items:center!important;
 }
 body.virt-900.fp-album-view.virt9651-phone.virt9659-discography-active
 #virtUnifiedExtraRow>:not(#virt9659DiscoSort){display:none!important}
 body.virt-900.fp-album-view.virt9651-phone.virt9659-discography-active
 #virt9659DiscoSort{margin:0 auto!important}
}

/* 0.965-9 WIP — three equally clear portrait discography actions. */
@media(max-width:700px) and (orientation:portrait){
 body.virt-900.fp-album-view.virt9651-phone.virt9659-discography-active #virt9659DiscoSort{
  border:0!important;background:transparent!important;border-radius:0!important;
  display:flex!important;align-items:center!important;justify-content:center!important;
  gap:8px!important;min-height:40px!important;
 }
 body.virt-900.fp-album-view.virt9651-phone.virt9659-discography-active #virt9659DiscoSort>button{
  border:1px solid #855270!important;border-radius:999px!important;
  background:#2b1b2c!important;color:#f7e9ef!important;
  padding:0 clamp(12px,3.5vw,22px)!important;min-height:38px!important;
  font-size:clamp(11px,3vw,13px)!important;
 }
 body.virt-900.fp-album-view.virt9651-phone.virt9659-discography-active #virt9659DiscoSort>button.on{
  border-color:var(--accent,#b9799e)!important;
  background:color-mix(in srgb,var(--accent,#b9799e) 30%,#2b1b2c)!important;
 }
}

/* 0.965-15 — compact strip for consultation; large transport in Lecture.
   One set of actual controls and progress, one measured contextual row. */
body.virt-900{--virt-lower-height:72px;--virt-lower-offset:0px;--virt-bottom-safe:env(safe-area-inset-bottom,0px);--virt14-progress:23px;--virt14-main:43px;--virt14-bar-height:72px}
body.virt-900.virt-mini-plus-open{--virt-lower-offset:var(--virt-lower-height)}
body.virt-900:is(.fp-album-view,.fp-library-navigation,.fp-playlist-view) #miniplayer{
 position:fixed!important;z-index:140!important;bottom:calc(var(--virt-lower-offset) + var(--virt-bottom-safe))!important;
 left:0!important;right:0!important;top:auto!important;width:100%!important;max-width:none!important;
 display:flex!important;flex-direction:column!important;align-items:stretch!important;justify-content:center!important;
 height:var(--virt14-bar-height)!important;min-height:var(--virt14-bar-height)!important;max-height:var(--virt14-bar-height)!important;
 gap:3px!important;padding:1px max(6px,env(safe-area-inset-right,0px)) 1px max(6px,env(safe-area-inset-left,0px))!important;
 overflow:visible!important;transform:none!important;cursor:default!important;box-sizing:border-box!important;
 transition:bottom .18s ease,background .35s ease,border-color .35s ease!important;
}
body.virt-900 #miniplayer .virt14-main{
 display:grid!important;grid-template-columns:minmax(0,1fr) 132px 44px;gap:4px;align-items:stretch;min-width:0;height:var(--virt14-main);flex:none;
}
body.virt-900:is(.fp-album-view,.fp-library-navigation,.fp-playlist-view) #miniplayer .mini-seekzone{
 position:relative!important;grid-area:auto!important;inset:auto!important;transform:none!important;
 display:block!important;width:100%!important;height:var(--virt14-progress)!important;flex:none;
 border:1px solid #855270;border-radius:999px;overflow:hidden;background:#271d2a;color:#f7e9ef;box-sizing:border-box;
}
body.virt-900 #miniplayer #miniProgress{position:absolute!important;inset:0 auto 0 0!important;height:100%!important;pointer-events:none;max-width:100%;border-radius:0!important;background:color-mix(in srgb,var(--adaptive-mini-accent,var(--accent)) 43%,#271d2a)!important}
body.virt-900 #miniplayer .virt14-times{position:relative;display:grid;grid-template-columns:minmax(0,1fr) auto minmax(0,1fr);height:100%;align-items:center;padding:0 10px;gap:3px;font-size:.78rem;line-height:1;font-variant-numeric:tabular-nums;text-shadow:0 1px 2px #000;pointer-events:none}
body.virt-900 #miniplayer .virt14-times>span:first-child{justify-self:start}
body.virt-900 #miniplayer .virt14-times>strong{justify-self:center;font-size:.92rem;font-weight:750}
body.virt-900 #miniplayer .virt14-times>span:last-child{justify-self:end}
body.virt-900:is(.fp-album-view,.fp-library-navigation,.fp-playlist-view) #miniplayer .virt14-main .minileft,
body.virt-900:is(.fp-album-view,.fp-library-navigation,.fp-playlist-view) #miniplayer .virt14-main .minicontrols,
body.virt-900:is(.fp-album-view,.fp-library-navigation,.fp-playlist-view) #miniplayer .virt14-main #miniPlus{
 position:relative!important;inset:auto!important;transform:none!important;grid-area:auto!important;
 max-width:none!important;min-width:0!important;box-sizing:border-box!important;margin:0!important;
 border:0!important;border-radius:0!important;background:transparent!important;color:#f7e9ef!important;
 height:var(--virt14-main)!important;min-height:var(--virt14-main)!important;max-height:var(--virt14-main)!important;
}
body.virt-900:is(.fp-album-view,.fp-library-navigation,.fp-playlist-view) #miniplayer .virt14-main .minileft{
 width:100%!important;display:flex!important;align-items:center!important;gap:5px!important;padding:3px 6px 3px 4px!important;cursor:default!important;overflow:hidden;
}
body.virt-900 #miniplayer .virt14-artslot{position:relative;display:grid;place-items:center;flex:0 0 34px;width:34px;height:34px;overflow:hidden;border-radius:7px;background:#17191e;color:#aab0ba}
body.virt-900:is(.fp-album-view,.fp-library-navigation,.fp-playlist-view) #miniplayer .minileft .miniart{display:block!important;position:absolute;inset:0;width:100%!important;height:100%!important;border-radius:7px!important;object-fit:cover}
body.virt-900 #miniplayer .minileft .miniart[hidden],body.virt-900 #miniplayer .minileft[hidden]{display:none!important}
body.virt-900 #miniplayer .minitext{min-width:0;flex:1;overflow:hidden;text-align:left}
body.virt-900 #miniplayer .minititle{display:block!important;overflow:hidden!important;white-space:nowrap;line-height:1.15!important;font-size:clamp(.72rem,1.3vw,.92rem)!important;margin:0!important}
body.virt-900 #miniplayer #minititle{display:inline-block;white-space:nowrap;min-width:max-content;transform:translateX(0)}
body.virt-900 #miniplayer #minisub{display:block!important;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;font-size:.68rem;line-height:1.15;opacity:.8;margin:2px 0 0!important}
body.virt-900:is(.fp-album-view,.fp-library-navigation,.fp-playlist-view) #miniplayer .virt14-main .minicontrols{
 display:grid!important;grid-template-columns:repeat(3,minmax(0,1fr));align-items:center;justify-content:stretch;gap:0!important;width:132px!important;padding:0!important;overflow:visible!important;
}
body.virt-900:is(.fp-album-view,.fp-library-navigation,.fp-playlist-view) #miniplayer .virt14-main .minicontrols .minibtn{
 width:100%!important;min-width:0!important;max-width:none!important;height:42px!important;min-height:42px!important;
 display:flex!important;align-items:center!important;justify-content:center!important;border:1px solid transparent!important;background:transparent!important;
 color:inherit!important;box-shadow:none!important;padding:0!important;margin:0!important;position:relative!important;transform:none!important;
}
body.virt-900 #miniplayer .minibtn:disabled{opacity:.42;cursor:default}
/* R14-01: an absolute SVG under a static button was centred in the group. */
body.virt-900 #miniplayer .minibtn svg.transport-icon{position:static!important;inset:auto!important;transform:none!important;margin:0!important;width:24px!important;height:24px!important;flex:none;pointer-events:none}
body.virt-900:is(.fp-album-view,.fp-library-navigation,.fp-playlist-view) #miniplayer .virt14-main .minicontrols .minibtn.main{border-radius:50%!important;background:#2b202d!important;border-color:#80536e!important;color:#f7e9ef!important}
body.virt-900:is(.fp-album-view,.fp-library-navigation,.fp-playlist-view) #miniplayer .virt14-main #miniPlus{
 display:flex!important;flex-direction:column;align-items:center!important;justify-content:center!important;gap:0!important;padding:0!important;width:44px!important;min-width:44px!important;justify-self:end;
}
body.virt-900 #miniplayer #miniPlus::after{content:none!important}
body.virt-900 #miniplayer #miniPlus .virt14-plus-symbol{font-size:23px;line-height:19px}
body.virt-900 #miniplayer #miniPlus .virt14-plus-arrow{font-size:15px;line-height:10px}
body.virt-900 #miniplayer #miniPlus[aria-expanded="true"]{background:#421c2c!important;border-color:#c17a9c!important;border-radius:999px!important}
body.virt-900 #miniplayer #miniSeek{cursor:pointer}body.virt-900 #miniplayer.mini-idle #miniSeek{cursor:default}
body.virt-900 #miniplayer.mini-idle .minileft{opacity:.7}
/* Only the large historical controls and the time rail are visible in Lecture.
   Reuse the original nodes (including Plus and Stop), not duplicate handlers. */
body.virt-900.virt14-live{--virt14-main:50px;--virt14-bar-height:79px}
body.virt-900.virt14-live #miniplayer .virt14-main{display:flex!important;justify-content:center;order:0}
body.virt-900.virt14-live:is(.fp-album-view,.fp-library-navigation,.fp-playlist-view) #miniplayer .virt14-main .minileft{display:none!important}
body.virt-900.virt14-live #miniplayer #miniSeek{order:1}
body.virt-900.virt14-live #miniplayer .virt14-main .minicontrols{
 display:grid!important;grid-template-columns:repeat(5,minmax(0,1fr));align-items:center;justify-items:center;
 width:min(100%,390px)!important;height:100%!important;gap:4px!important;
}
body.virt-900.virt14-live:is(.fp-album-view,.fp-library-navigation,.fp-playlist-view) #miniplayer .virt14-main .minicontrols button,
body.virt-900.virt14-live:is(.fp-album-view,.fp-library-navigation,.fp-playlist-view) #miniplayer .virt14-main .minicontrols #miniPlus{
 position:relative!important;inset:auto!important;transform:none!important;display:flex!important;
 align-items:center!important;justify-content:center!important;box-sizing:border-box!important;
 width:50px!important;height:50px!important;min-width:0!important;min-height:0!important;max-width:100%!important;max-height:100%!important;
 padding:0!important;margin:0!important;border:1px solid #875979!important;border-radius:50%!important;
 background:#2b202d!important;color:#f7e9ef!important;box-shadow:inset 0 1px 1px #ffffff1a!important;
}
body.virt-900.virt14-live #miniplayer .virt14-main .minicontrols button:disabled{opacity:.42}
body.virt-900.virt14-live:is(.fp-album-view,.fp-library-navigation,.fp-playlist-view) #miniplayer .virt14-main .minicontrols #minipp{background:color-mix(in srgb,var(--accent) 25%,#2b202d)!important}
body.virt-900.virt14-live #miniplayer .virt14-main .minicontrols #miniPlus{justify-self:center;gap:0!important}
body.virt-900 #miniplayer #virt14StopButton .virt15-stop-label{display:none}
body.virt-900 #miniplayer #virt14StopButton svg{display:block;width:24px;height:24px;pointer-events:none}
body.virt-900 #miniplayer #virt14StopButton[hidden]{display:none!important}
body.virt-900 .virt15-live-title{font-size:clamp(.95rem,2.4vw,1.22rem);font-weight:750;line-height:1.25;text-align:center;overflow-wrap:anywhere;min-width:0;margin:0;padding:2px 6px}
body.virt-900 .virt15-live-title:empty{display:none}
body.virt-900.fp-album-view.virt15-catalogue-live:not(.virt9651-phone) .head-identity #brand{pointer-events:auto!important;cursor:pointer!important}
body.virt-900.fp-album-view.virt15-catalogue-live:not(.virt9651-phone) .head-identity #brand::after{content:"⌄"!important;display:inline!important;margin-left:6px;color:#ad7597}
@media (orientation:landscape) and (max-height:450px){
 body.virt-900.virt14-live{--virt14-main:44px;--virt14-bar-height:73px}
 body.virt-900.virt14-live:is(.fp-album-view,.fp-library-navigation,.fp-playlist-view) #miniplayer .virt14-main .minicontrols button,
body.virt-900.virt14-live:is(.fp-album-view,.fp-library-navigation,.fp-playlist-view) #miniplayer .virt14-main .minicontrols #miniPlus{width:44px!important;height:44px!important}
}

body.virt-900:is(.fp-album-view,.fp-library-navigation,.fp-playlist-view) #miniPlusPanel{
 bottom:var(--virt-bottom-safe)!important;height:auto!important;min-height:48px!important;
 max-height:45vh!important;max-height:max(72px,45dvh)!important;box-sizing:border-box!important;
 flex-wrap:wrap!important;gap:6px!important;padding:6px clamp(8px,2.1vw,32px)!important;
 overflow-x:hidden!important;overflow-y:auto!important;align-content:center!important;
 display:flex!important;justify-content:flex-end!important;align-items:center!important;
}
body.virt-900 #miniPlusPanel[hidden]{display:none!important}
body.virt-900.virt-mini-plus-open #miniPlusPanel:not([hidden]){animation:virtLowerSlideIn .18s ease both}
@keyframes virtLowerSlideIn{from{transform:translateY(100%)}to{transform:translateY(0)}}
body.virt-900 #miniPlusPanel #virtPlayerActions{display:flex!important;flex:1 1 100%!important;min-width:0!important;max-width:100%;flex-wrap:wrap;justify-content:space-evenly!important;align-items:center;gap:6px!important}
body.virt-900 #miniPlusPanel #virtPlayerActions button,body.virt-900 .virt965-actions button{
 display:inline-flex!important;align-items:center!important;justify-content:center!important;position:static!important;transform:none!important;
 min-height:40px!important;min-width:0!important;width:auto!important;padding:7px 11px!important;gap:4px;
 border:1px solid #855270!important;border-radius:999px!important;background:#2b1b2c!important;color:#f7e9ef!important;
 font:inherit!important;font-size:.81rem!important;font-weight:650!important;white-space:nowrap;box-shadow:none!important;
}
body.virt-900 #miniPlusPanel #virtPlayerActions button[hidden],body.virt-900 #virt14AlbumTech[hidden]{display:none!important}
body.virt-900 #miniPlusPanel #virtPlayerActions button:disabled{opacity:.42;cursor:default}
body.virt-900 #miniPlusPanel #virtPlayerActions button svg,body.virt-900 .virt965-actions button svg{display:none!important}
body.virt-900 #miniPlusPanel #virtPlayerActions button::after,body.virt-900 .virt965-actions button::after{content:none!important}
body.virt-900 #miniPlusPanel #virtPlayerActions button.on,body.virt-900 .virt965-actions button.on{border-color:var(--accent)!important;box-shadow:inset 0 0 0 1px var(--accent)!important}
body.virt-900 #miniPlusPanel #virt14StopButton{margin-left:auto!important}
body.virt-900.virt14-consult #miniPlusPanel #virtPlayerActions{flex:0 0 auto!important;order:2}
body.virt-900 #virt14AlbumTech{order:1;flex:1 1 130px;min-width:0;line-height:1.25;font-size:.78rem;color:var(--text);overflow-wrap:anywhere}
body.virt-900 #virt14TrackTech,.virt14-tracktech{font-size:.78rem;line-height:1.3;opacity:.82;text-align:center;padding:5px}
body.virt-900:is(.fp-library-navigation,.fp-playlist-view) .wrap{padding-bottom:calc(var(--virt14-bar-height) + 10px + var(--virt-lower-offset) + var(--virt-bottom-safe))!important}
body.virt-900:is(.fp-album-view,.fp-library-navigation,.fp-playlist-view) .toast{bottom:calc(var(--virt14-bar-height) + 8px + var(--virt-lower-offset) + var(--virt-bottom-safe))!important}
@media (orientation:landscape) and (min-width:700px){
 body.virt-900.fp-album-view .wrap{height:calc(100dvh - var(--virt14-bar-height) - var(--virt-lower-offset) - var(--virt-bottom-safe))!important}
}
@media (orientation:portrait) and (min-width:701px), (orientation:landscape) and (max-width:699px){
 body.virt-900.fp-album-view:not(.virt9651-phone) .wrap{padding-bottom:calc(var(--virt14-bar-height) + 10px + var(--virt-lower-offset) + var(--virt-bottom-safe))!important}
}
@media(max-width:700px) and (orientation:portrait){
 body.virt-900.fp-album-view.virt9651-phone .wrap{height:calc(100dvh - var(--virt14-bar-height) - var(--virt-lower-offset) - var(--virt-bottom-safe))!important;min-height:0!important;padding-bottom:8px!important}
 body.virt-900.fp-album-view.virt9651-phone .virt9651-player{height:auto!important;min-height:0!important;justify-content:flex-start!important;row-gap:8px!important;padding-bottom:10px!important}
 body.virt-900.fp-album-view.virt9651-phone .virt9651-volume{order:2!important}
 body.virt-900.fp-album-view.virt9651-phone .virt9651-track{order:3!important;font-size:clamp(1rem,4.2vw,1.25rem)!important;font-weight:750;white-space:normal;overflow-wrap:anywhere;min-height:0}
 body.virt-900.fp-album-view.virt9651-phone .virt9651-tech{order:4!important;display:block!important;white-space:normal!important;margin:0!important;min-height:0;opacity:.72}
 body.virt-900.fp-album-view.virt9651-phone .virt9651-tech:empty{display:none!important}
}
body.virt-900 .virt965-album{max-width:1050px;margin:0 auto;padding:10px 6px 14px;min-width:0}
body.virt-900 .virt965-summary{display:grid;grid-template-columns:minmax(0,1fr) min(33vw,145px);gap:10px;align-items:center}
body.virt-900 .virt965-albumdetails{min-width:0}
body.virt-900 .virt965-label{font-size:.68rem;opacity:.75;margin:0 0 3px}
body.virt-900 .virt965-artist,body.virt-900 .virt965-title{font-size:1rem;font-weight:700;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;margin:0 0 9px}
body.virt-900 .virt965-cover{width:100%;aspect-ratio:1;object-fit:contain;background:var(--panel);border-radius:12px}
body.virt-900 .virt965-actions{display:flex;gap:5px;align-items:center;flex-wrap:wrap}
body.virt-900 .virt965-trackhead{display:grid;grid-template-columns:minmax(0,1fr) auto minmax(0,1fr);gap:6px;align-items:center;margin:12px 0 6px}
body.virt-900 .virt965-trackhead .virt965-playalbum{justify-self:end;white-space:nowrap}
body.virt-900 .virt965-trackhead .virt14-in-progress{grid-column:2;white-space:nowrap}
body.virt-900 .virt965-trackhead .virt14-in-progress[hidden]{visibility:hidden;display:block!important}
body.virt-900 .virt965-tracks{display:flex;flex-direction:column;min-width:0}
body.virt-900 .virt965-track{display:grid;grid-template-columns:28px 16px minmax(0,1fr) 54px 40px;align-items:center;gap:4px;min-height:47px;width:100%;border-bottom:1px solid #2e3138;background:transparent;padding:3px 2px;box-sizing:border-box}
body.virt-900.virt14-consult #virtDiscographyButton{display:inline-flex!important;white-space:nowrap}
body.virt-900 .virt965-track .virt965-tracktitle{min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;font-size:.88rem;text-align:left;border:0;background:transparent;color:inherit;padding:9px 0;font:inherit;cursor:pointer}
body.virt-900 .virt965-track .virt965-num,body.virt-900 .virt965-track .virt965-duration{font-size:.78rem;font-variant-numeric:tabular-nums;text-align:center}
body.virt-900 .virt965-track .virt14-row-icon{visibility:hidden;text-align:center;font-size:.78rem}
body.virt-900 .virt965-track.virt14-current{background:#ffffff12}
body.virt-900 .virt965-track.virt14-current .virt965-tracktitle{font-weight:750}
body.virt-900 .virt965-track.virt14-current .virt14-row-icon{visibility:visible}
body.virt-900 .virt965-track .virt14-row-time{display:grid;place-items:center;width:54px}
body.virt-900 .virt965-track .virt14-see{font:inherit;font-size:.78rem;padding:5px;min-height:34px;width:54px;border-radius:999px}
body.virt-900 .virt965-track .virt14-see[hidden],body.virt-900 .virt965-track .virt965-duration[hidden]{display:none!important}
body.virt-900 .virt965-track .virt14-add{border:0;background:transparent;color:inherit;min-height:40px;font-size:1.1rem;cursor:pointer}
body.virt-900 .virt965-disc{font-size:.78rem;font-weight:700;opacity:.8;padding:10px 3px 4px}
body.virt-900 .virt14-remote-current{display:flex;flex-direction:column;align-items:center;text-align:center;gap:8px;padding:12px}
body.virt-900 #virt14RemoteVolume,body.virt-900 #virt15QueueVolume{flex:none;align-self:center;width:min(90%,350px);display:flex;justify-content:center}body.virt-900 #virt14RemoteVolume #mpf3-volume,body.virt-900 #virt15QueueVolume #mpf3-volume{display:flex!important;width:100%;align-items:center}
body.virt-900 .virt14-remote-current img{width:min(65vw,38dvh,350px);aspect-ratio:1;object-fit:contain;background:var(--panel);border-radius:12px}
/* The upper Plus must not shrink or be covered by the adjacent controls.
   Compact the existing header at narrow widths without relocating its controls. */
body.virt-900:is(.fp-album-view,.fp-library-navigation) #virtUnifiedNav>.virt-unified-plus{flex:0 0 auto!important;position:relative;z-index:2;min-width:42px}
body.virt-900.virt14-live #virtUnifiedNav>.virt-unified-lyrics,
body.virt-900.virt14-live #virtUnifiedNav>.virt-unified-lyrics-divider{display:none!important}
@media (max-width:760px) and (orientation:landscape){
 body.virt-900:is(.fp-album-view,.fp-library-navigation) #virtUnifiedNav{gap:4px!important;padding-left:6px!important;padding-right:6px!important}
 body.virt-900:is(.fp-album-view,.fp-library-navigation) #virtUnifiedNav>.virt-nav-separator{margin:0 2px!important}
 body.virt-900:is(.fp-album-view,.fp-library-navigation) #virtUnifiedNav>.virt-unified-plus{padding:7px 8px!important;font-size:.78rem!important}
}
@media (max-width:400px) and (orientation:portrait){
 body.virt-900:is(.fp-album-view,.fp-library-navigation) #virtUnifiedNav>.virt-unified-brand .virt-unified-word{display:none}
 body.virt-900:is(.fp-album-view,.fp-library-navigation) #virtUnifiedNav>.virt-unified-plus{padding:7px 6px!important;font-size:.74rem!important}
 body.virt-900:is(.fp-album-view,.fp-library-navigation) #virtUnifiedNav>.virt-discography-button{max-width:78px;overflow:hidden;text-overflow:ellipsis}
}
/* R14-03: evenly distribute the visible commands; consultation is the exception. */
body.virt-900:not(.virt14-consult) #miniPlusPanel #virtPlayerActions>button:not([hidden]){
 flex:0 1 auto;min-width:0!important;max-width:100%;
}
@media (orientation:portrait){
 body.virt-900:not(.virt14-consult) #miniPlusPanel #virtPlayerActions>button:not([hidden]){
  flex:1 1 0;min-width:max-content!important;
 }
}
body.virt-900.virt14-consult #miniPlusPanel:not([hidden]) #virtPlayerActions{justify-content:flex-end!important}
body.virt-900.virt-mini-plus-open.fp-album-view .wrap{height:calc(100dvh - var(--virt14-bar-height) - var(--virt-lower-offset) - var(--virt-bottom-safe))!important}
@media(max-width:360px){body.virt-900 .virt965-summary{grid-template-columns:minmax(0,1fr) 92px}body.virt-900 .virt965-actions button{padding:5px 7px!important;font-size:.72rem!important}}
@media(prefers-reduced-motion:reduce){
 body.virt-900:is(.fp-album-view,.fp-library-navigation,.fp-playlist-view) #miniplayer{transition:none!important}
 body.virt-900.virt-mini-plus-open #miniPlusPanel:not([hidden]){animation:none!important}
 body.virt-900 #miniplayer #minititle{transform:none!important}
}
</style></head><body><div class="wrap">
<nav id="virtUnifiedNav" class="virt-unified-nav virt-910 virt-source-control" aria-label="Barre Virtuoso commune"><button type="button" id="virtUnifiedSourceButton" class="virt-unified-brand source-title" aria-label="Choisir une bibliothèque" aria-haspopup="true" aria-controls="virtUnifiedSourceMenu" aria-expanded="false" onclick="toggleQuickSources(event)"><span class="virt-unified-logo" aria-hidden="true"><svg viewBox="0 0 48 42" width="43" height="37" fill="none" xmlns="http://www.w3.org/2000/svg"><path d="M3 10Q10 28 16 36Q21 17 29 12Q33 9 45 6" stroke="currentColor" stroke-width="3.5" stroke-linecap="round" stroke-linejoin="round"/><path d="M28 12Q31 6 37 4" stroke="currentColor" stroke-width="1.3" stroke-linecap="round" opacity=".55"/></svg></span><span class="virt-unified-word">Virtuoso</span><span class="virt-unified-chevron" aria-hidden="true">▾</span></button><div id="virtUnifiedSourceMenu" class="quick-source-menu" role="group" aria-label="Bibliothèques musicales"></div><span class="virt-nav-separator" aria-hidden="true"></span><div class="virt-nav-pill" role="group" aria-label="Artistes ou Albums"><span class="virt-pill-glider" aria-hidden="true"></span><div class="virt-artist-control"><button type="button" class="virt-artist-button virt-selected" aria-pressed="true" aria-label="Artistes : un deuxième appui ouvre le classement" aria-haspopup="true" aria-expanded="false" aria-controls="virtUnifiedArtistMenu" data-virt-target="artists" onclick="virtArtistPress(event)">Artistes ▾</button><div id="virtUnifiedArtistMenu" class="virt-artist-menu" role="group" aria-label="Mode de classement des artistes"><button type="button" data-group="artist" onclick="chooseArtistGrouping('artist')">Artistes</button><button type="button" data-group="albumartist" onclick="chooseArtistGrouping('albumartist')">Artistes de l’album</button></div></div><button type="button" class="virt-albums-button" aria-pressed="false" data-virt-target="albums" onclick="virtUnifiedNavigateAlbums()">Albums</button></div><span class="virt-nav-separator" aria-hidden="true"></span><button type="button" class="virt-unified-settings" aria-label="Réglages" title="Réglages" onclick="window.location.href='/settings'"><svg viewBox="0 0 24 24" width="23" height="23" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.7 1.7 0 0 0 .34 1.88l.06.06-2.86 2.86-.06-.06A1.7 1.7 0 0 0 15 19.4a1.7 1.7 0 0 0-1 1.56V21h-4v-.04A1.7 1.7 0 0 0 9 19.4a1.7 1.7 0 0 0-1.88.34l-.06.06-2.86-2.86.06-.06A1.7 1.7 0 0 0 4.6 15 1.7 1.7 0 0 0 3 14H3v-4h.04A1.7 1.7 0 0 0 4.6 9a1.7 1.7 0 0 0-.34-1.88L4.2 7.06 7.06 4.2l.06.06A1.7 1.7 0 0 0 9 4.6 1.7 1.7 0 0 0 10 3.04V3h4v.04A1.7 1.7 0 0 0 15 4.6a1.7 1.7 0 0 0 1.88-.34l.06-.06 2.86 2.86-.06.06A1.7 1.7 0 0 0 19.4 9 1.7 1.7 0 0 0 20.96 10H21v4h-.04A1.7 1.7 0 0 0 19.4 15Z"/></svg></button><span class="virt-nav-separator" aria-hidden="true"></span><button type="button" class="virt-unified-search" aria-label="Rechercher" title="Recherche" onclick="virtOpenSearch()"><svg viewBox="0 0 24 24" width="23" height="23" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" aria-hidden="true"><circle cx="10.8" cy="10.8" r="6.5"/><path d="m16 16 5 5"/></svg></button><div id="virtUnifiedVolume" class="virt-unified-volume" aria-label="Volume de lecture"><div id="mpf3-volume" class="mpf3-volume"><span id="mpf3-vol-icon" aria-hidden="true">◖</span><input id="mpf3-volume-range" type="range" min="0" max="100" value="0" oninput="previewMpf3Volume(this.value)" onchange="commitMpf3Volume(this.value)" aria-label="Volume audio"><span id="mpf3-volume-value">—</span></div></div><div class="virt-unified-sort" role="group" aria-label="Trier les pochettes"><button type="button" class="virt-unified-sort-reverse" onclick="virtReverseSort()" title="Inverser le sens de tri" aria-label="Inverser le sens de tri">↕</button><span class="virt-unified-sort-label">Trier</span><button type="button" class="virt-unified-sort-mode" onclick="virtCycleUnifiedSort()" aria-label="Choisir le classement">Alpha</button></div><span class="virt-nav-separator virt-unified-sort-divider" aria-hidden="true"></span><div class="virt-unified-aspect"><button type="button" class="virt-unified-aspect-trigger" aria-label="Aspect des pochettes" aria-expanded="false" aria-controls="virtUnifiedAspectPanel" onclick="virtToggleVisual()">Aspect ▾</button><div id="virtUnifiedAspectPanel" class="virt-visual-pop virt-unified-aspect-panel" hidden><div class="virt-visual-size"><label for="virtUnifiedCoverRange">Taille des pochettes</label><input id="virtUnifiedCoverRange" type="range" min="90" max="250" step="5" value="150" oninput="virtSetCoverSize(this.value)"></div><div class="virt-visual-ratio"><label for="virtUnifiedRatioRange">Apparence des pochettes</label><input id="virtUnifiedRatioRange" type="range" min="100" max="128" step="1" value="107" oninput="virtSetCoverRatio(this.value)"></div></div></div><button type="button" id="virtDiscographyButton" class="virt-discography-button" onclick="virtToggleDiscography()" aria-pressed="false" title="Afficher la discographie de cet artiste">Discographie</button><span class="virt-nav-separator virt-discography-divider" aria-hidden="true"></span><button type="button" id="virtUnifiedLyrics" class="virt-unified-lyrics" onclick="virtToggleUnifiedLyrics()" disabled title="Vérification des paroles…">Paroles</button><span class="virt-nav-separator virt-unified-lyrics-divider" aria-hidden="true"></span><span class="virt-nav-separator virt-unified-plus-divider" aria-hidden="true"></span><button type="button" class="virt-unified-plus" aria-label="Afficher les informations complémentaires" title="Plus" aria-expanded="false" aria-controls="virtUnifiedExtraRow" onclick="virtToggleUnifiedPlus()">Plus <span class="virt-unified-plus-chevron" aria-hidden="true">▾</span></button><div id="virtUnifiedExtraRow" class="virt-unified-extra-row" hidden><div id="virtPlayerContextNav" class="virt-player-context-nav" aria-label="Navigation de la lecture"><button type="button" onclick="showSide('playlist')">File d’attente</button><button type="button" onclick="openPlaylist()">Playlists</button><button type="button" onclick="filtersSoon()">Filtres</button></div><div id="virtDiscographyTools" class="virt-discography-tools" hidden><div class="virt-discography-aspect"><button type="button" onclick="virtDiscographyToggleAspect()" aria-expanded="false" id="virtDiscographyAspectButton">Aspect ▾</button><div id="virtDiscographyAspectMenu" class="virt-discography-aspect-menu" hidden><label>Taille <input type="range" min="70" max="185" step="5" oninput="virtDiscographySetSize(this.value)" id="virtDiscographySize"></label><label>Proportions <input type="range" min="100" max="128" step="1" oninput="virtDiscographySetRatio(this.value)" id="virtDiscographyRatio"></label></div></div><button type="button" id="virtDiscographySortButton" onclick="virtDiscographyToggleSort()">Trier : Chrono ▾</button></div><button type="button" class="virt-unified-genres" onclick="virtGoGenres()" title="Afficher les genres musicaux">Genres ▾</button><div class="virt-unified-library-stats" aria-label="Informations sur la bibliothèque"><strong>Bibliothèque</strong><span>Artistes <b id="virtUnifiedStatArtists">—</b></span><span>Albums <b id="virtUnifiedStatAlbums">—</b></span><span>Titres <b id="virtUnifiedStatTracks">—</b></span><span>Durée <b id="virtUnifiedStatDuration">—</b></span></div></div></nav>
<div class="head"><div class="head-identity"><button id="brand" class="brand source-title" type="button" aria-label="Choisir une source musicale" aria-haspopup="true" aria-expanded="false" aria-controls="quickSourceMenu" onclick="toggleQuickSources(event)">Virtuoso ▾</button><div id="quickSourceMenu" class="quick-source-menu" role="group" aria-label="Sources musicales"></div><div class="version">(Beta5.11 · APK_0.965-15)</div><div id="crumb" class="crumb">Artistes</div></div><div id="headAlbum" class="head-album"></div>
<div class="top-center"><button id="artistViewToggle" class="navbtn artist-view-toggle" onclick="toggleArtistView()" title="Mode Mur" aria-label="Changer l’affichage des artistes">▦</button><button id="albumViewToggle" class="navbtn artist-view-toggle" onclick="toggleAlbumView()" title="Mode Liste" aria-label="Changer l’affichage des albums" style="display:none">☰</button><button class="navbtn on" data-nav="artists" id="artistGroupingNav" onclick="artists()">Artistes</button><button class="navbtn" data-nav="albums" onclick="contextualAlbums()">Albums</button><button class="navbtn" data-nav="playlist" onclick="openPlaylist()">Playlist</button><button class="navbtn" data-nav="filters" onclick="window.location.href='/filters'">Filtres</button><button id="filterQuickToggle" class="filter-state-capsule" onclick="toggleFiltersView(event)" title="Défiltrer" aria-label="Défiltrer"><svg class="funnel-svg" viewBox="0 0 24 24" aria-hidden="true"><path d="M3 5h18l-7 8v5.2l-4 2V13L3 5z" fill="currentColor"/><line class="filter-slash" x1="4" y1="3" x2="20" y2="21" stroke="currentColor" stroke-width="2.3" stroke-linecap="round"/></svg></button></div>
<div class="top-right"><div class="settings-wrap"><button class="btn header-gear" onclick="window.location.href='/settings'" title="Réglages">⚙</button><div id="settingsMenu" class="settings-menu"><div class="settings-title">Bibliothèque</div><div class="settings-library">CA1000T</div><div class="settings-title">Réglages</div><button id="artistGroupingChoice" onclick="toggleArtistGrouping()">Tu préfères voir tes artistes directement ? Clique ici…</button><button onclick="refreshLibrary()">Sésame, rafraîchis-toi !</button><button onclick="window.location.href='/upnp'">Sources et sorties audio</button><div class="settings-title">Apparence</div><button onclick="window.location.href='/appearance'">Couleurs et apparence</button><button onclick="showVersion();settingsMenu.classList.remove('show')">Version de FredPlayer</button></div></div></div></div>
<div id="content"><div class="cs fp-library-wait fp-first-scan"><span class="spin"></span><div class="scan-panel"><div class="scan-title">Je découvre ta bibliothèque…</div><div class="scan-sub">Première indexation en cours. Merci pour ta patience : MP3F prépare les artistes, albums et pochettes pour les prochains démarrages.</div><div id="scanCounter" class="scan-counter">Préparation du scan…</div></div></div></div><div id="bottomnav" class="bottom-nav"></div></div>

<div id="miniplayer" class="miniplayer mini-idle">
 <div id="miniSeek" class="mini-seekzone" aria-label="Progression de la piste" onclick="seekFromMiniPlayer(event)">
  <div id="miniProgress" class="mini-progress" aria-hidden="true"></div>
  <div class="virt14-times"><span id="miniRemaining" title="Durée totale">—</span><strong id="miniDuration" title="Temps écoulé">—</strong><span id="miniElapsed" title="Temps restant">—</span></div>
 </div>
 <div class="virt14-main">
  <div class="minileft" aria-label="Informations sur la musique jouée"><span class="virt14-artslot" aria-hidden="true"><span>♫</span><img id="miniart" class="miniart" alt="" hidden></span><div class="minitext"><div class="minititle"><span id="minititle">—</span></div><div id="minisub" class="minisub"></div></div></div>
  <div class="minicontrols" role="group" aria-label="Commandes de lecture"><button class="minibtn" id="miniPrev" aria-label="Précédent" onclick="event.stopPropagation();prev()"><svg class="transport-icon" xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round" stroke-linecap="round"><path d="M9 9v14" stroke-width="2.7"/><path d="M23 9.5 12 16 23 22.5Z" fill="currentColor" stroke="none"/></svg></button><button id="minipp" class="minibtn main" aria-label="Lecture ou Pause" onclick="event.stopPropagation();miniPlayPause()"><svg class="transport-icon" xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round" stroke-linecap="round"><path d="M12 8.5 24 16 12 23.5Z" fill="currentColor" stroke="none"/></svg></button><button class="minibtn" id="miniNext" aria-label="Suivant" onclick="event.stopPropagation();nextTrack()"><svg class="transport-icon" xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round" stroke-linecap="round"><path d="M23 9v14" stroke-width="2.7"/><path d="M9 9.5 20 16 9 22.5Z" fill="currentColor" stroke="none"/></svg></button></div>
  <button type="button" class="mini-plus" id="miniPlus" aria-label="Afficher les commandes complémentaires" aria-expanded="false" aria-controls="miniPlusPanel" onclick="virtToggleMiniPlus(event)"><span class="virt14-plus-symbol" aria-hidden="true">+</span><span class="virt14-plus-arrow" aria-hidden="true">⌄</span></button>
 </div>
</div><div id="miniPlusPanel" class="mini-plus-panel" hidden>
 <div id="virtPlayerActions" class="virt-player-actions" aria-label="Commandes audio">
  <button id="virt14AlbumButton" type="button" onclick="virtOpenPlayingAlbum()">Album</button>
  <button id="virt14LyricsButton" type="button" onclick="virt14ToggleLyrics()">Paroles</button>
  <button id="playerVisualToggle" class="player-visual-toggle" type="button" onclick="virt14ToggleVu()" title="Afficher les VU-mètres">VU-mètres</button>
  <button id="castAudioButton" class="art-tool" data-virt-label="Cast" onclick="openCastDestinations(event)" title="Choisir une destination audio" aria-label="Cast et destinations"><svg viewBox="0 0 32 32" width="22" height="22" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><rect x="5" y="7" width="23" height="18" rx="2"/><path d="M5 19a8 8 0 0 1 8 8M5 13a14 14 0 0 1 14 14"/><circle cx="6" cy="26" r="1.4" fill="currentColor" stroke="none"/></svg><span id="virt14CastLabel">Cast</span></button><button id="qualityAudioButton" class="art-tool" onclick="openAudioQuality(event)" title="Rendu" aria-label="Rendu"><svg viewBox="0 0 32 32" width="22" height="22" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M6 9h20M6 16h20M6 23h20"/><circle cx="12" cy="9" r="3" fill="#171b20"/><circle cx="22" cy="16" r="3" fill="#171b20"/><circle cx="15" cy="23" r="3" fill="#171b20"/></svg><span>Rendu</span></button>
  <button id="virt14StopButton" type="button" onclick="stopit()" aria-label="Arrêter"><span class="virt15-stop-label">Stop</span><svg viewBox="0 0 24 24" aria-hidden="true"><rect x="6" y="6" width="12" height="12" rx="1" fill="currentColor"/></svg></button>
 </div>
 <div id="virt14AlbumTech" aria-label="Informations techniques de l’album" hidden></div>
</div><dialog id="virtSearchDialog" class="virt-search-dialog"><form onsubmit="return virtCommitSearch(event)"><strong id="virtSearchTitle">Rechercher dans la vue</strong><input id="virtSearchInput" placeholder="Artiste ou album…" autocomplete="off" aria-label="Rechercher"><button type="button" onclick="document.getElementById('virtSearchDialog').close()">Fermer</button></form></dialog><div id="toast" class="toast"></div><script>
/* 0.964 — Move the ORIGINAL library controls (and event handlers) into the
   portrait Plus row; restore their exact DOM positions outside portrait. */
const virtPortraitSlots=[];
function virtReflowPortraitTools(){
 const shouldUse=window.matchMedia('(orientation:portrait) and (max-width:700px)').matches
     &&document.body.classList.contains('fp-library-navigation');
 const row=document.getElementById('virtUnifiedExtraRow');
 if(!row)return;
 let holder=document.getElementById('virtPortraitTools');
 if(shouldUse){
  if(!holder){holder=document.createElement('div');holder.id='virtPortraitTools';row.appendChild(holder)}
  if(!virtPortraitSlots.length){
   const nodes=[
    document.querySelector('#virtUnifiedNav>.virt-unified-aspect'),
    document.querySelector('#virtUnifiedNav>.virt-unified-sort'),
    document.querySelector('#virtUnifiedExtraRow>.virt-unified-genres')
   ];
   if(nodes.some(n=>!n))return;
   nodes.forEach(node=>{
    const slot=document.createComment('portrait tools original position');
    node.parentNode.insertBefore(slot,node);
    virtPortraitSlots.push({node,slot});
   });
   const divider=document.createElement('span');
   divider.className='virt-portrait-divider';
   divider.setAttribute('aria-hidden','true');
   holder.append(virtPortraitSlots[0].node,virtPortraitSlots[1].node,divider,virtPortraitSlots[2].node);
   const filters=document.createElement('button');
   filters.type='button';filters.className='virt-portrait-filters';
   filters.textContent='Filtres ▾';filters.onclick=filtersSoon;
   holder.appendChild(filters);
  }
 }else{
  virtPortraitSlots.forEach(({node,slot})=>{slot.parentNode.insertBefore(node,slot);slot.remove()});
  virtPortraitSlots.length=0;
  if(holder)holder.remove();
 }
}
window.addEventListener('resize',virtReflowPortraitTools);
window.addEventListener('orientationchange',virtReflowPortraitTools);
new MutationObserver(virtReflowPortraitTools).observe(document.body,{attributes:true,attributeFilter:['class']});
setTimeout(virtReflowPortraitTools,0);

// 0.965-13 — independent contextual rows, each with an 8s inactivity delay.
const virtContextUpperDelay=8000,virtLowerDelay=8000;
const virtSmallLandscape=()=>window.matchMedia('(orientation:landscape) and (min-width:700px) and (max-height:600px)').matches;
const virtSmallPortrait=()=>window.matchMedia('(orientation:portrait) and (max-width:700px)').matches;
const virtSupportsContextAutoHide=()=>document.body.classList.contains('fp-album-view')||
 ((virtSmallLandscape()||virtSmallPortrait())&&document.body.classList.contains('fp-library-navigation'));
let virtContextTimer=null,virtContextGeneration=0,virtContextPointerDown=false;
function virtContextOpen(){return virtSupportsContextAutoHide()&&document.body.classList.contains('virt-unified-plus-open')}
function virtContextCancel(){clearTimeout(virtContextTimer);virtContextTimer=null;virtContextGeneration++}
function virtContextClose(){
 virtContextCancel();virtContextPointerDown=false;
 const upper=document.getElementById('virtUnifiedExtraRow'),upBtn=document.querySelector('.virt-unified-plus');
 const wasOpen=document.body.classList.contains('virt-unified-plus-open')||(upper&&!upper.hidden);
 if(upper)upper.hidden=true;if(upBtn)upBtn.setAttribute('aria-expanded','false');
 document.body.classList.remove('virt-unified-plus-open');
 if(!wasOpen)return;
 // Keep the historical Aspect and discography cleanup of the upper row.
 virtVisualOpen=false;virtSyncVisualPanels();
 const aspect=document.getElementById('virtDiscographyAspectMenu'),aspectButton=document.getElementById('virtDiscographyAspectButton');
 if(aspect)aspect.hidden=true;if(aspectButton)aspectButton.setAttribute('aria-expanded','false');
 virtDiscographyAspectOpen=false;clearTimeout(virtDiscographyIdle);
}
function virtContextReset(){
 virtContextCancel();
 // The second row stays open while consulting the phone discography.
 if(document.body.classList.contains('virt9651-phone')&&typeof virt9651Central!=='undefined'&&virt9651Central==='disco')return;
 if(!virtContextOpen()||virtContextPointerDown)return;
 const generation=virtContextGeneration;
 virtContextTimer=setTimeout(()=>{if(generation===virtContextGeneration&&virtContextOpen()&&!virtContextPointerDown)virtContextClose()},virtContextUpperDelay);
}
function virtContextEvent(e){
 if(!virtContextOpen())return;
 const target=e.target;
 if(target&&target.closest&&target.closest('#virtUnifiedExtraRow,#virtUnifiedAspectPanel,#virtDiscographyAspectMenu,#virtDiscographyWall,#sidepanel'))virtContextReset();
}
document.addEventListener('pointerdown',e=>{
 if(!virtContextOpen())return;
 if(e.target.closest&&e.target.closest('#virtUnifiedExtraRow,#virtUnifiedAspectPanel,#virtDiscographyAspectMenu')){
  virtContextPointerDown=true;virtContextCancel();
 }
},true);
document.addEventListener('pointerup',()=>{if(virtContextPointerDown){virtContextPointerDown=false;virtContextReset()}},true);
document.addEventListener('pointercancel',()=>{if(virtContextPointerDown){virtContextPointerDown=false;virtContextReset()}},true);
document.addEventListener('input',virtContextEvent,true);
document.addEventListener('keydown',virtContextEvent,true);
document.addEventListener('scroll',virtContextEvent,true);

let virtLowerTimer=null,virtLowerGeneration=0,virtLowerAnchor=null,virtLowerView=null,virtLowerPageHidden=false;
const virtLowerPointers=new Set(),virtLowerPopups=new Set();
function virtLowerOpen(){
 const panel=document.getElementById('miniPlusPanel');
 return !!(panel&&!panel.hidden&&document.body.classList.contains('virt-mini-plus-open'));
}
function virtLowerCancel(){clearTimeout(virtLowerTimer);virtLowerTimer=null;virtLowerGeneration++}
function virtLowerAnchorValid(){
 return !!(virtLowerAnchor&&virtLowerAnchor.isConnected&&virtLowerView===view&&
   virtLowerAnchor.id==='miniPlus');
}
function virtLowerReset(){
 virtLowerCancel();
 if(!virtLowerOpen()||!virtLowerAnchorValid()||virtLowerPageHidden||document.hidden||virtLowerPointers.size||virtLowerPopups.size)return;
 const generation=virtLowerGeneration;
 virtLowerTimer=setTimeout(()=>{
  if(generation!==virtLowerGeneration)return;
  virtLowerTimer=null;
  if(virtLowerOpen()&&virtLowerAnchorValid()&&!virtLowerPageHidden&&!document.hidden&&!virtLowerPointers.size&&!virtLowerPopups.size)virtCloseLowerPanel();
 },virtLowerDelay);
}
function virtRegisterLowerPopup(popup,anchor){
 if(virtLowerOpen()&&anchor&&anchor.closest&&anchor.closest('#miniPlusPanel')){
  virtLowerPopups.add(popup);virtLowerCancel();
 }
}
function virtReleaseLowerPopup(popup,rearm=true){
 if(virtLowerPopups.delete(popup)&&rearm)virtLowerReset();
}
function virtCloseLowerPanel(){
 virtLowerCancel();virtLowerPointers.clear();virtLowerAnchor=null;virtLowerView=null;
 const panel=document.getElementById('miniPlusPanel');if(panel)panel.hidden=true;
 document.body.classList.remove('virt-mini-plus-open');virtSyncLowerPlusAnchors(false);
 // Clear only floating windows owned by this row. No transport calls.
 for(const popup of [...virtLowerPopups]){
  if(popup===mp3fQualityPopup)closeAudioQuality(false);
  else if(popup===mp3fCastPopup)closeCastDestinations(false);
  else {virtLowerPopups.delete(popup);popup.remove()}
 }
 virtLowerPopups.clear();
}
function virtLowerReconcile(){
 if(virtLowerOpen()){
  if(!virtLowerAnchorValid()||document.body.classList.contains('virt-unified-plus-open')){virtCloseLowerPanel();return}
  for(const popup of [...virtLowerPopups]){
   if(!popup.isConnected){
    if(popup===mp3fQualityPopup)closeAudioQuality(false);
    else if(popup===mp3fCastPopup)closeCastDestinations();
    else virtReleaseLowerPopup(popup);
   }
  }
 }else if(virtLowerAnchor||virtLowerPopups.size)virtCloseLowerPanel();
}
function virtLowerInteraction(e){
 if(virtLowerOpen()&&e.target&&e.target.closest&&e.target.closest('#miniPlusPanel'))virtLowerReset();
}
document.addEventListener('pointerdown',e=>{
 if(virtLowerOpen()&&e.target&&e.target.closest&&e.target.closest('#miniPlusPanel')){
  virtLowerPointers.add(e.pointerId);virtLowerCancel();
 }
},true);
function virtLowerPointerEnd(e){if(virtLowerPointers.delete(e.pointerId))virtLowerReset()}
document.addEventListener('pointerup',virtLowerPointerEnd,true);
document.addEventListener('pointercancel',virtLowerPointerEnd,true);
for(const event of ['click','input','keydown','scroll','wheel'])document.addEventListener(event,virtLowerInteraction,true);
function virtLowerSuspend(){virtLowerCancel();virtLowerPointers.clear()}
document.addEventListener('visibilitychange',()=>{
 if(document.hidden)virtLowerSuspend();
 else {virtLowerReconcile();virtLowerReset()}
});
window.addEventListener('pagehide',()=>{virtLowerPageHidden=true;virtLowerSuspend()});
window.addEventListener('pageshow',()=>{virtLowerPageHidden=false;virtLowerReconcile();virtLowerReset()});
window.addEventListener('blur',()=>{if(virtLowerPointers.size){virtLowerPointers.clear();virtLowerReset()}});
function virtLowerReflow(){virtLowerReconcile();if(virtLowerOpen())virtLowerReset()}
window.addEventListener('resize',virtLowerReflow);
window.addEventListener('orientationchange',virtLowerReflow);
document.addEventListener('DOMContentLoaded',()=>{
 // Observe only structural changes, never treat a playback refresh as an interaction.
 const observer=new MutationObserver(virtLowerReconcile);
 observer.observe(document.body,{childList:true,attributes:true,attributeFilter:['class']});
 const content=document.getElementById('content');if(content)observer.observe(content,{childList:true});
});
function virtSetUpperOpen(open){
 if(!open){virtContextClose();return}
 virtCloseLowerPanel();virtContextCancel();virtContextPointerDown=false;
 const row=document.getElementById('virtUnifiedExtraRow'),btn=document.querySelector('.virt-unified-plus');
 if(!row||!btn)return;
 row.hidden=false;btn.setAttribute('aria-expanded','true');
 document.body.classList.add('virt-unified-plus-open');virtContextReset();
}
function virtPositionLowerPopup(popup,anchor){
 if(!popup||!anchor||!anchor.isConnected||!anchor.closest('#miniPlusPanel')||popup.parentElement!==document.body)return;
 const rect=anchor.getBoundingClientRect();
 const space=Math.max(40,rect.top-12);
 popup.style.boxSizing='border-box';
 popup.style.maxWidth='calc(100vw - 16px)';
 popup.style.maxHeight=space+'px';
 const width=popup.getBoundingClientRect().width,height=popup.getBoundingClientRect().height;
 popup.style.left=Math.max(8,Math.min(rect.left,window.innerWidth-width-8))+'px';
 popup.style.top=Math.max(6,rect.top-height-6)+'px';
}
function virtSyncLowerPanelGeometry(){
 const panel=document.getElementById('miniPlusPanel');
 if(!panel||panel.hidden||!document.body.classList.contains('virt-mini-plus-open'))return;
 const height=Math.ceil(panel.getBoundingClientRect().height);
 if(height>0){
  const value=height+'px';if(document.body.style.getPropertyValue('--virt-lower-height')!==value)document.body.style.setProperty('--virt-lower-height',value)
 }
 if(typeof mp3fQualityPopup!=='undefined')virtPositionLowerPopup(mp3fQualityPopup,mp3fQualityAnchor);
 if(typeof mp3fCastPopup!=='undefined')virtPositionLowerPopup(mp3fCastPopup,mp3fCastAnchor);
}
document.addEventListener('DOMContentLoaded',()=>{
 const panel=document.getElementById('miniPlusPanel');
 if(panel){
  if(typeof ResizeObserver!=='undefined')new ResizeObserver(virtSyncLowerPanelGeometry).observe(panel);
  panel.addEventListener('animationend',virtSyncLowerPanelGeometry);
 }
});
window.addEventListener('resize',virtSyncLowerPanelGeometry);
// Both portrait and common anchors control the same panel.
function virtSyncLowerPlusAnchors(open){
 const el=document.getElementById('miniPlus');if(el){el.setAttribute('aria-expanded',String(open));el.querySelector('.virt14-plus-symbol').textContent=open?'−':'+';el.querySelector('.virt14-plus-arrow').textContent=open?'⌃':'⌄';el.setAttribute('aria-label',open?'Masquer les commandes complémentaires':'Afficher les commandes complémentaires')}
}
function virtToggleMiniPlus(ev){
 const panel=document.getElementById('miniPlusPanel');
 if(!panel)return;
 if(virtLowerOpen()){virtCloseLowerPanel();return}
 const anchor=ev&&ev.currentTarget||document.getElementById('miniPlus');
 if(!anchor||!anchor.isConnected)return;
 virtContextClose(); // absolute exclusion, including Aspect and obsolete upper timers.
 virtLowerAnchor=anchor;virtLowerView=view;
 panel.hidden=false;document.body.classList.add('virt-mini-plus-open');virtSyncLowerPlusAnchors(true);
 virtSyncLowerPanelGeometry();virtLowerReset();void virtReadAudioEngine().catch(()=>{});
}
function fpIcon(name){const a={play:'<path d="M12 8.5 24 16 12 23.5Z" fill="currentColor" stroke="none"/>',pause:'<rect x="9.5" y="9.5" width="4.6" height="13" rx=".7" fill="currentColor" stroke="none"/><rect x="17.9" y="9.5" width="4.6" height="13" rx=".7" fill="currentColor" stroke="none"/>',prev:'<path d="M9 9v14" stroke-width="2.7"/><path d="M23 9.5 12 16 23 22.5Z" fill="currentColor" stroke="none"/>',next:'<path d="M23 9v14" stroke-width="2.7"/><path d="M9 9.5 20 16 9 22.5Z" fill="currentColor" stroke="none"/>',stop:'<rect x="9.5" y="9.5" width="13" height="13" rx=".8" fill="currentColor" stroke="none"/>',image:'<rect x="4" y="4" width="24" height="24" rx="3"/><circle cx="11" cy="11" r="2"/><path d="m5 23 7-7 5 5 4-4 7 7"/>',meter:'<path d="M5 23a11 11 0 0 1 22 0M16 23l7-12"/><circle cx="16" cy="23" r="1"/>',meterOff:'<path d="M5 23a11 11 0 0 1 22 0M16 23l7-12"/><circle cx="16" cy="23" r="1"/><path d="M4 28 28 4"/>',info:'<circle cx="16" cy="16" r="12"/><path d="M16 14v9M16 9v1"/>',tags:'<path d="M5 5h14l9 9-14 14-9-9z"/><circle cx="12" cy="12" r="2"/>'};return '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32" class="transport-icon" width="24" height="24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'+(a[name]||'')+'</svg>'}
const FP_VERSION='Beta5.11 · APK_0.965-15';
// UI-only controls: no reindex, no changes to the audio engines.
const virtCoverStorageKey='virtuoso900.cover-size.';
function virtCoverView(){return view==='artists'?'artists':(view==='albums'?'artist-albums':'all-albums')}
function virtCoverSize(){return Math.max(90,Math.min(250,Number(localStorage.getItem(virtCoverStorageKey+virtCoverView()))||150))}
function virtSetCoverSize(value){
 const n=Math.max(90,Math.min(250,Number(value)||150));
 localStorage.setItem(virtCoverStorageKey+virtCoverView(),String(n));
 document.documentElement.style.setProperty('--virt-cover-width',n+'px');
 const el=document.getElementById('virtCoverRange');if(el)el.value=String(n);
 virtApplyCoverGeometry();
}
const virtRatioStorageKey='virtuoso902.cover-ratio.';
function virtCoverRatio(){const raw=Number(localStorage.getItem(virtRatioStorageKey+virtCoverView()));return Number.isFinite(raw)&&raw>=1&&raw<=1.28?raw:1.07}
function virtSetCoverRatio(value){
 const n=Math.max(100,Math.min(128,Number(value)||107));
 localStorage.setItem(virtRatioStorageKey+virtCoverView(),String(n/100));
 document.documentElement.style.setProperty('--virt-cover-ratio',(n/100).toFixed(2));
 const el=document.getElementById('virtRatioRange');if(el)el.value=String(n);
 virtApplyCoverGeometry();
}
// Applies to the real DOM after each render, overriding older fixed-column rules.
// Only library wall images are affected; album detail artwork and list mode stay unchanged.
function virtApplyCoverGeometry(){
 const width=virtCoverSize(),ratio=virtCoverRatio();
 document.documentElement.style.setProperty('--virt-cover-width',width+'px');
 document.documentElement.style.setProperty('--virt-cover-ratio',ratio.toFixed(2));
 const gridList=document.querySelectorAll('#content .all-album-grid,#content .album-grid,#content > .grid');
 gridList.forEach(grid=>{
   if(grid.classList.contains('album-list'))return;
   grid.style.setProperty('display','grid','important');
   grid.style.setProperty('grid-template-columns',`repeat(auto-fill,minmax(min(100%, ${width}px),1fr))`,'important');
   grid.querySelectorAll('.card > img.thumb').forEach(img=>{
     img.style.setProperty('width','100%','important');
     img.style.setProperty('height','auto','important');
     img.style.setProperty('aspect-ratio',String(ratio),'important');
     img.style.setProperty('object-fit','cover','important');
     img.style.setProperty('object-position','center','important');
   });
 });
}
// The existing library renderer replaces #content.innerHTML; update the new nodes.
document.addEventListener('DOMContentLoaded',()=>{
 const root=document.getElementById('content');
 if(!root)return;
 let queued=false;
 new MutationObserver(()=>{
   if(queued)return;queued=true;
   requestAnimationFrame(()=>{queued=false;virtApplyCoverGeometry()});
 }).observe(root,{childList:true,subtree:false});
});
let virtFilterMode='Tous';
function virtChooseFilter(mode){virtFilterMode=mode;document.querySelectorAll('.virt-chip').forEach(x=>x.classList.toggle('on',x.dataset.filter===mode));document.querySelectorAll('.virt-filter-select').forEach(x=>x.value=mode);virtFilterVisible(mode==='Tous'?'':(mode==='Favoris'?'':mode==='Récents'?'':mode==='Hi-Res'?'':''));if(mode!=='Tous')toastMsg('Filtre '+mode+' : sélection visuelle — catalogue non modifié')}
// 0.910 — Compact toolbar: existing sources, views, sorting and cover geometry.
let virtVisualOpen=false,virtExtrasOpen=false;
function virtToggleExtras(){virtExtrasOpen=!virtExtrasOpen;document.querySelectorAll('.virt-extra-row').forEach(el=>el.hidden=!virtExtrasOpen);document.querySelectorAll('.virt-extras-toggle').forEach(el=>{el.setAttribute('aria-expanded',String(virtExtrasOpen));el.textContent=virtExtrasOpen?'⌃':'⌄'})}
function virtPlacePlayerVolume(){
 const slot=document.getElementById('virtUnifiedVolume'),volume=document.getElementById('mpf3-volume');
 if(slot&&volume&&volume.parentElement!==slot)slot.appendChild(volume);
}
function virtPlacePlayerActions(){virt14PlaceContextControls();syncAudioQualityButtons(lastState||{})}
function virtToggleUnifiedPlus(){
 const row=document.getElementById('virtUnifiedExtraRow'),btn=document.querySelector('.virt-unified-plus');
 if(!row||!btn)return;
 const expanded=btn.getAttribute('aria-expanded')!=='true';
 virtSetUpperOpen(expanded);
 if(expanded&&document.body.classList.contains('fp-library-navigation'))void virtUpdateStats();
 if(expanded&&document.body.classList.contains('fp-album-view'))void virtRefreshPlusEngine();
}
let virtPlusAudioEngine='';
async function virtRefreshPlusEngine(){
 try{
  const r=await fetch('/api/audio-engine',{cache:'no-store'});
  if(!r.ok)return;
  const d=await r.json();
  virtPlusAudioEngine=d.audio_output==='renderer'?'UPnP / Renderer':(d.engine==='virtuoso'?'Virtuoso USB':(d.engine==='android'?'Android':''));
  virtSyncPlusTech(lastState);
 }catch(e){}
}
function virtSyncPlusTech(s){
 if(!document.body.classList.contains('fp-album-view'))return;
 const put=(id,value)=>{const e=document.getElementById(id);if(e)e.textContent=value||'—'};
 const active=!!(s&&s.active);
 put('virtPlusCodec',active&&s.codec&&s.codec!=='Audio'?String(s.codec):'—');
 put('virtPlusBitrate',active&&Number(s.bits)>0?String(s.bits)+' bits':'—');
 put('virtPlusSample',active&&Number(s.sample_rate)>0?fmtRate(s.sample_rate):'—');
 put('virtPlusBits',active&&Number(s.bitrate)>0?String(s.bitrate)+' kb/s':'—');
 const remote=s&&(s.external_renderer||s.audio_output==='renderer');
 const engine=remote?'UPnP / Renderer':(s&&s.audio_engine==='virtuoso'?'Virtuoso USB':(s&&s.audio_engine==='android'?'Android':virtPlusAudioEngine));
 put('virtPlusEngine',active?engine:'—');
}

/* 0.947 — Discography consultation is isolated from playback and the album view. */
let virtDiscographyActive=false,virtDiscographyRows=[],virtDiscographySort='chrono';
let virtDiscographyChosen=null,virtDiscographyRequest=0,virtDiscographyIdle=null;
let virtDiscographyAspectOpen=false;
let virtDiscographyLastAction=0;
function virtDiscographySize(){return Math.max(70,Math.min(185,Number(localStorage.getItem('virtuoso.discography.size'))||110))}
function virtDiscographyRatio(){const n=Number(localStorage.getItem('virtuoso.discography.ratio'));return n>=1&&n<=1.28?n:1.07}
function virtDiscographySetSize(n){
 localStorage.setItem('virtuoso.discography.size',String(Math.max(70,Math.min(185,Number(n)||110))));
 virtDiscographyRenderWall();virtDiscographyResetIdle();
}
function virtDiscographySetRatio(n){
 localStorage.setItem('virtuoso.discography.ratio',String(Math.max(100,Math.min(128,Number(n)||107))/100));
 virtDiscographyRenderWall();virtDiscographyResetIdle();
}
// Interactions with the consultation view postpone the return to the live queue.
document.addEventListener('pointerdown',e=>{
 if(virtDiscographyActive&&e.target.closest('#virtDiscographyWall,#sidepanel,#virtDiscographyTools'))virtDiscographyLastAction=Date.now();
},true);
document.addEventListener('scroll',e=>{
 if(virtDiscographyActive&&e.target.closest&&e.target.closest('#virtDiscographyWall,#sidepanel'))virtDiscographyLastAction=Date.now();
},true);
document.addEventListener('keydown',e=>{
 if(virtDiscographyActive&&e.target.closest&&e.target.closest('#virtDiscographyWall,#sidepanel,#virtDiscographyTools'))virtDiscographyLastAction=Date.now();
},true);
function virtDiscographySetTop(open){virtSetUpperOpen(open)}
function virtDiscographyResetIdle(){
 virtDiscographyLastAction=Date.now();
 clearTimeout(virtDiscographyIdle);
 virtContextReset();
}
function virtDiscographyToggleAspect(){
 if(!virtDiscographyActive)return;
 virtDiscographyAspectOpen=!virtDiscographyAspectOpen;
 const menu=document.getElementById('virtDiscographyAspectMenu'),btn=document.getElementById('virtDiscographyAspectButton');
 if(menu)menu.hidden=!virtDiscographyAspectOpen;
 if(btn)btn.setAttribute('aria-expanded',String(virtDiscographyAspectOpen));
 virtDiscographyResetIdle();
}
function virtDiscographyToggleSort(){
 if(!virtDiscographyActive)return;
 virtDiscographySort=virtDiscographySort==='chrono'?'alpha':'chrono';
 localStorage.setItem('virtuoso.discography.sort',virtDiscographySort);
 virtDiscographyRenderWall();virtDiscographyResetIdle();
}
function virtDiscographyRenderWall(){
 if(!virtDiscographyActive)return;
 const wall=document.getElementById('virtDiscographyWall');if(!wall)return;
 const rows=[...virtDiscographyRows].sort((a,b)=>virtDiscographySort==='alpha'
  ?String(a.title||'').localeCompare(String(b.title||''),'fr',{sensitivity:'base'})
  :(Number(a.year)||9999)-(Number(b.year)||9999)||String(a.title||'').localeCompare(String(b.title||''),'fr',{sensitivity:'base'}));
 const size=virtDiscographySize(),ratio=virtDiscographyRatio();
 wall.style.setProperty('--disco-size',size+'px');
 wall.style.setProperty('--disco-ratio',String(ratio));
 wall.innerHTML=rows.length?rows.map((a,i)=>'<button class="virt-discography-album'+(String(virtDiscographyChosen)===String(a.id)?' selected':'')+
  '" type="button" data-disco-index="'+i+'" title="'+esc(a.title||'Album')+'"><img src="'+esc(a.art||'')+'" loading="lazy" alt=""><span>'+
  (a.year&&a.year<9999?esc(a.year)+' · ':'')+esc(a.title||'Album')+'</span></button>').join('')
  :'<p class="virt-discography-empty">Aucun album pour cet artiste.</p>';
 wall.onclick=e=>{const b=e.target.closest('[data-disco-index]');if(!b)return;const item=rows[Number(b.dataset.discoIndex)];if(item)void virtDiscographySelect(item)};
 const sortBtn=document.getElementById('virtDiscographySortButton');if(sortBtn)sortBtn.textContent='Trier : '+(virtDiscographySort==='chrono'?'Chrono':'Alpha')+' ▾';
 const sizeInput=document.getElementById('virtDiscographySize'),ratioInput=document.getElementById('virtDiscographyRatio');
 if(sizeInput)sizeInput.value=String(size);if(ratioInput)ratioInput.value=String(Math.round(ratio*100));
}
async function virtDiscographySelect(item){
 if(!virtDiscographyActive||!item)return;
 virtDiscographyChosen=item.id;
 virtDiscographyRenderWall();
 sideMode='playlist';virtSyncUnifiedLyrics();
 const panel=document.getElementById('sidepanel');if(!panel)return;
 virtDiscographyResetIdle();
 panel.innerHTML='<div class="virt-discography-consult-title">'+esc(item.title||'Album')+'</div><div class="cs">Chargement des pistes…</div>';
 const request=++virtDiscographyRequest;
 try{
  const response=await fetch('/api/discography-tracks?id='+encodeURIComponent(item.id),{cache:'no-store'});
  const d=await response.json();if(!response.ok)throw Error(d.error||'Album indisponible');
  if(!virtDiscographyActive||request!==virtDiscographyRequest)return;
  let prevDisc=null,html='<div class="virt-discography-consult-title">'+esc(item.title||d.title||'Album')+'</div>';
  (d.tracks||[]).forEach((track,i)=>{
   const disc=Number(track.disc)||1;
   if(disc!==prevDisc){prevDisc=disc;if((d.tracks||[]).some(t=>Number(t.disc)>1))html+='<div class="virt-discography-disc">CD '+disc+'</div>'}
   html+='<button type="button" class="virt-discography-consult-track" data-discography-play="'+i+'" title="Lire cet album à partir de cette piste"><span>'+esc(track.track||i+1)+'</span><span>'+esc(track.title||'Piste')+'</span><span>'+fmtTime(track.duration||0)+'</span></button>';
  });
  panel.innerHTML=html||'<p>Aucune piste disponible.</p>';
  panel.onclick=ev=>{const btn=ev.target.closest('[data-discography-play]');if(btn){const i=Number(btn.dataset.discographyPlay);if(d.tracks?.[i])void virtDiscographyPlay(i,d.tracks[i])}};
  panel.scrollTop=0;
 }catch(e){if(virtDiscographyActive&&request===virtDiscographyRequest)panel.innerHTML='<p class="cs">'+esc(String(e.message||e))+'</p>'}
}
// Consultation is read-only until one explicit action requests playback.
let virtDiscographyLaunching=false;
async function virtDiscographyPlay(index=0,track=null){
 if(!virtDiscographyActive||!virtDiscographyChosen||virtDiscographyLaunching)return;
 const selected=virtDiscographyChosen;
 if(!Number.isInteger(index)||index<0)return;
 virtDiscographyLaunching=true;
 try{
  await openAlbum(selected);
  if(view!=='album-preview'||String(albumId)!==String(selected)||!virtPortraitAlbumData)throw Error('Album sélectionné indisponible');
  const i=track?virt14FindTrack(track,virtPortraitAlbumData.tracks):index;
  if(i<0)throw Error('Piste non identifiée avec certitude');
  await virtStartPortraitAlbum(i,!track&&i===0); // Explicit playback only.
 }catch(e){toastMsg('Lecture discographie : '+String(e.message||e))}
 finally{virtDiscographyLaunching=false}
}
function virtDiscographyClose(){
 virtDiscographyActive=false;virtDiscographyLastAction=0;virtDiscographyChosen=null;virtDiscographyRows=[];
 ++virtDiscographyRequest;clearTimeout(virtDiscographyIdle);
 virtDiscographyAspectOpen=false;
 const wall=document.getElementById('virtDiscographyWall'),shell=document.getElementById('playerVisualShell');
 if(wall)wall.hidden=true;if(shell)shell.hidden=false;
 const tools=document.getElementById('virtDiscographyTools'),menu=document.getElementById('virtDiscographyAspectMenu');
 if(tools)tools.hidden=true;if(menu)menu.hidden=true;
 const button=document.getElementById('virtDiscographyButton');
 if(button)button.setAttribute('aria-pressed','false');
 if(view==='album'){sideMode='playlist';renderSide();updateTrackVisualState(lastState||{});}
}
async function virt15DiscographyArtist(name){
 if(!name)return null;
 const matches=(a,b)=>String(a||'').trim().toLocaleLowerCase()===String(b||'').trim().toLocaleLowerCase();
 if(playingArtistId&&matches(playingArtistName,name))return playingArtistId;
 if(artistId&&matches(artistName,name))return artistId;
 const response=await fetch('/api/artists?group=albumartist',{cache:'no-store'});
 if(!response.ok)return null;
 const rows=await response.json(),found=(Array.isArray(rows)?rows:[]).filter(a=>matches(a.title,name));
 return found.length===1?found[0].id:null;
}
async function virtToggleDiscography(){
 if(view!=='album')return;
 if(virtDiscographyActive){virtDiscographyClose();virtDiscographySetTop(false);return}
 const name=albumInfo?.artist||lastState?.artist||'',gen=virtPresentationGeneration,request=++virtDiscographyRequest;
 virtDiscographyActive=true;virtDiscographyChosen=null;virtDiscographySort=localStorage.getItem('virtuoso.discography.sort')||'chrono';
 const shell=document.getElementById('playerVisualShell'),wall=document.getElementById('virtDiscographyWall'),tools=document.getElementById('virtDiscographyTools');
 if(shell)shell.hidden=true;if(wall){wall.hidden=false;wall.textContent='Chargement de la discographie…'}
 if(tools)tools.hidden=false;
 const button=document.getElementById('virtDiscographyButton');if(button)button.setAttribute('aria-pressed','true');
 virtDiscographyAspectOpen=false;
 const menu=document.getElementById('virtDiscographyAspectMenu');if(menu)menu.hidden=true;
 virtDiscographySetTop(true);virtDiscographyResetIdle();
 try{
  const artistKey=await virt15DiscographyArtist(name);
  if(request!==virtDiscographyRequest||gen!==virtPresentationGeneration||view!=='album'||!virtDiscographyActive)return;
  if(!artistKey)throw Error('Artiste introuvable pour cette discographie.');
  const response=await fetch('/api/albums?artist_id='+encodeURIComponent(artistKey)+'&sort=chrono&filters=0',{cache:'no-store'});
  const rows=await response.json();if(!response.ok||!Array.isArray(rows))throw Error('Discographie indisponible.');
  if(request!==virtDiscographyRequest||gen!==virtPresentationGeneration||view!=='album'||!virtDiscographyActive)return;
  virtDiscographyRows=rows.filter(a=>!/\s*all\s+albums?\s*/i.test(String(a.title||'').replace(/[()\[\]_-]+/g,' ').trim()));
  virtDiscographyRenderWall();
 }catch(e){if(request===virtDiscographyRequest&&gen===virtPresentationGeneration&&view==='album'&&virtDiscographyActive&&wall)wall.innerHTML='<p class="virt-discography-empty">'+esc(String(e.message||e))+'</p>'}
}

function virtSyncUnifiedLyrics(){
 const btn=document.getElementById('virtUnifiedLyrics');
 if(!btn)return;
 const showingLyrics=sideMode==='lyrics';
 btn.textContent=showingLyrics?"File d'attente":"Paroles";
 btn.disabled=!showingLyrics&&!lyricsAvailable;
 btn.title=showingLyrics?"Afficher la file d'attente":(lyricsAvailable?"Afficher les paroles":"Aucune parole disponible");
}
function virtToggleUnifiedLyrics(){
 if(view!=='album')return;
 if(sideMode==='lyrics')showSide('playlist');
 else if(lyricsAvailable)showSide('lyrics');
}
function virtToggleVisual(){virtVisualOpen=!virtVisualOpen;virtSyncVisualPanels();virtContextReset()}
function virtSyncVisualPanels(){document.querySelectorAll('.virt-visual-pop').forEach(p=>{p.hidden=!virtVisualOpen;const r=p.querySelector('#virtCoverRange, #virtUnifiedCoverRange');if(r)r.value=virtCoverSize();const ratio=p.querySelector('#virtRatioRange, #virtUnifiedRatioRange');if(ratio)ratio.value=Math.round(virtCoverRatio()*100)});const trigger=document.querySelector('.virt-unified-aspect-trigger');if(trigger)trigger.setAttribute('aria-expanded',String(virtVisualOpen))}
function virtSortLabel(){return view==='artists'?'Alphabétique':(view==='albums'?(sort==='chrono'?'Chronologique':'Alphabétique'):(allAlbumMode==='chrono'?'Chronologique':allAlbumMode==='genres'?'Genres':'Alphabétique'))}
function virtSyncSortLabel(){document.querySelectorAll('.virt-current-sort').forEach(el=>el.textContent=virtSortLabel());const ub=document.querySelector('.virt-unified-sort-mode');if(ub){const artist=view==='artists';ub.disabled=artist;ub.textContent=artist?'Alpha':((view==='albums'?sort:allAlbumMode)==='chrono'?'Chrono':'Alpha');ub.title=artist?'Classement alphabétique fixe pour les artistes':'Alterner Alpha / Chrono';}document.querySelectorAll('.virt-sort-trigger').forEach(el=>{const artist=view==='artists';el.disabled=artist;el.setAttribute('aria-haspopup',artist?'false':'true');const chevron=el.querySelector('.virt-sort-chevron');if(chevron)chevron.hidden=artist})}
function virtCycleUnifiedSort(){if(view==='artists')return;const current=view==='albums'?sort:allAlbumMode;virtSortSelect(current==='chrono'?'alpha':'chrono')}
function virtToggleSort(){if(view==='artists')return;const p=document.querySelector('.virt-sort-pop');if(p)p.hidden=!p.hidden;virtSyncSortLabel()}
function virtSortSelect(val){
 document.querySelectorAll('.virt-sort-pop').forEach(p=>p.hidden=true);
 if(val==='playlist'){openPlaylist();return}
 if(val==='recent'){virtChooseFilter('Récents');return}
 if(val==='alpha'||val==='chrono'||val==='genres'){
   if(view==='allalbums'){setAllAlbumMode(val)}
   else if(view==='albums'&&val!=='genres'){setArtistAlbumSort(val)}
   else toastMsg('Tri disponible en vue Albums');
 }
 virtSyncSortLabel();
}
function virtSortDirectionKey(){return 'virtuoso910.sort-direction.'+(view==='albums'?'artist-albums.':'all-albums.')+(view==='albums'?sort:allAlbumMode)}
function virtDescending(){return localStorage.getItem(virtSortDirectionKey())==='desc'}
/* 0.917 — Search album data BEFORE building wall/list/genre cards.
   Filtering the DOM after rendering is fragile when the album wall is rebuilt. */
function virtSearchNormalize(s){return String(s||'').normalize('NFD').replace(/[\u0300-\u036f]/g,'').toLowerCase().trim()}
function virtVisibleAlbumRows(){
 const q=(view==='albums'||view==='allalbums')?virtSearchNormalize(virtSearchTerm):'';
 const rows=q?albumRows.filter(a=>virtSearchNormalize([a.title,a.artist_name,a.artist].filter(Boolean).join(' ')).includes(q)):albumRows;
 return virtDescending()?[...rows].reverse():rows;
}
let virtGenresReturnMode='alpha';
async function virtGoGenres(){
 if(view==='allalbums'&&allAlbumMode==='genres'){
  await setAllAlbumMode(virtGenresReturnMode==='genres'?'alpha':virtGenresReturnMode);
  return;
 }
 if(view==='allalbums'&&allAlbumMode!=='genres')virtGenresReturnMode=allAlbumMode;
 else if(view!=='allalbums')virtGenresReturnMode=allAlbumMode==='genres'?'alpha':allAlbumMode;
 if(view!=='allalbums')await allAlbums();
 if(allAlbumMode!=='genres')await setAllAlbumMode('genres');
}
function virtReverseSort(){
 if(view==='artists'){const key='virtuoso912.artists.sort-direction';localStorage.setItem(key,localStorage.getItem(key)==='desc'?'asc':'desc');renderArtists();return}
 if(view!=='allalbums'&&view!=='albums')return;
 localStorage.setItem(virtSortDirectionKey(),virtDescending()?'asc':'desc');
 if(view==='albums')renderArtistAlbums(false);else renderAllAlbums();
}

function virtLibraryTools(){
 const selectedTab=(view==='albums'||view==='allalbums')?'albums':'artists';
 const stats='<aside class="virt-stats" aria-label="Informations sur la bibliothèque"><div><span>Artistes '+(artistGrouping==='albumartist'?'de l’album':'')+'</span><b id="virtStatArtists">—</b></div><div><span>Albums</span><b id="virtStatAlbums">—</b></div><div><span>Titres</span><b id="virtStatTracks">—</b></div><div><span>Durée totale</span><b id="virtStatDuration">—</b></div></aside>';
 const chips=['Tous','Hi-Res','Favoris','Récents'].map(t=>'<button type="button" class="virt-chip '+(t===virtFilterMode?'on':'')+'" data-filter="'+t+'" '+(t==='Tous'?'onclick="virtChooseFilter(\'Tous\')"':'disabled title="Filtre en préparation"')+'>'+t+'</button>').join('');
 return '<div class="virt-library-tools virt-910">'
 +'<div class="virt-main-controls">'
 +'<div class="virt-source-control"><button type="button" class="virt-toolbar-brand source-title" aria-label="Choisir une bibliothèque" aria-haspopup="true" aria-expanded="false" aria-controls="virtToolbarSourceMenu" onclick="toggleQuickSources(event)">Virtuoso ▾</button><div id="virtToolbarSourceMenu" class="quick-source-menu" role="group" aria-label="Sources musicales"></div></div>'
 +'<span class="virt-nav-separator" aria-hidden="true"></span>'
 +'<div class="virt-nav-pill" role="group" aria-label="Artistes ou Albums"><span class="virt-pill-glider" aria-hidden="true"></span><div class="virt-artist-control"><button type="button" class="virt-artist-button ' + (selectedTab==='artists'?'virt-selected':'') + '" aria-pressed="' + String(selectedTab==='artists') + '" aria-label="Artistes : un deuxième appui ouvre le classement" aria-haspopup="true" aria-expanded="false" aria-controls="virtArtistMenu" data-virt-target="artists" onclick="virtArtistPress(event)">Artistes ▾</button><div id="virtArtistMenu" class="virt-artist-menu" role="group" aria-label="Mode de classement des artistes"><button type="button" data-group="artist" onclick="chooseArtistGrouping(\'artist\')">Artistes</button><button type="button" data-group="albumartist" onclick="chooseArtistGrouping(\'albumartist\')">Artistes de l’album</button></div></div><button type="button" class="virt-albums-button ' + (selectedTab==='albums'?'virt-selected':'') + '" aria-pressed="' + String(selectedTab==='albums') + '" data-virt-target="albums" onclick="virtNavigateAlbums()">Albums</button></div>'
 +'<button type="button" class="virt-search-btn" onclick="virtOpenSearch()" aria-label="Rechercher" title="Recherche"><svg viewBox="0 0 24 24" width="21" height="21" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round"><circle cx="10.8" cy="10.8" r="6.5"/><path d="m16 16 5 5"/></svg></button>'
 +'<div class="virt-visual-control"><button type="button" class="virt-tool-button" onclick="virtToggleVisual()" aria-expanded="'+String(virtVisualOpen)+'">Visuel ▾</button><div class="virt-visual-pop" '+(virtVisualOpen?'':'hidden')+'><div class="virt-visual-size"><label for="virtCoverRange">Taille des pochettes</label><input id="virtCoverRange" type="range" min="90" max="250" step="5" value="'+virtCoverSize()+'" oninput="virtSetCoverSize(this.value)"></div><div class="virt-visual-ratio"><label for="virtRatioRange">Apparence des pochettes</label><input id="virtRatioRange" type="range" min="100" max="128" step="1" value="'+Math.round(virtCoverRatio()*100)+'" oninput="virtSetCoverRatio(this.value)"></div></div></div>'
 +'<div class="virt-sort-control"><div class="virt-sort-capsule"><button type="button" class="virt-sort-reverse" onclick="virtReverseSort()" title="Inverser le sens de tri" aria-label="Inverser le sens de tri">↕</button><button type="button" class="virt-tool-button virt-sort-trigger" onclick="virtToggleSort()" '+(view==='artists'?'disabled':'')+'>Trier : <span class="virt-current-sort">'+virtSortLabel()+'</span> <span class="virt-sort-chevron" '+(view==='artists'?'hidden':'')+'>▾</span></button></div><div class="virt-sort-pop" hidden><button type="button" onclick="virtSortSelect(\'alpha\')">Alphabétique</button><button type="button" onclick="virtSortSelect(\'chrono\')">Chronologique</button><button type="button" onclick="virtSortSelect(\'genres\')">Genres</button><hr><button type="button" onclick="virtSortSelect(\'playlist\')">Playlist</button></div></div>'
 +'<button type="button" class="virt-extras-toggle virt-icon-btn" aria-label="Afficher les commandes complémentaires" aria-expanded="'+String(virtExtrasOpen)+'" onclick="virtToggleExtras()">'+(virtExtrasOpen?'⌃':'⌄')+'</button>'
 +'<button type="button" class="virt-settings-btn virt-icon-btn" onclick="window.location.href=\'/settings\'" aria-label="Réglages" title="Réglages">⚙</button>'
 +'</div>'
 +'<div class="virt-extra-row" '+(virtExtrasOpen?'':'hidden')+'><div class="virt-filters">'+chips+'<button type="button" class="virt-chip" onclick="virtGoGenres()">Genres</button><button type="button" class="virt-chip" onclick="openPlaylist()">Playlist</button><button type="button" class="virt-chip" onclick="view===\'artists\'?toggleArtistView():toggleAlbumView()">Mur / Liste</button><button type="button" class="virt-chip" onclick="window.location.href=\'/filters\'">Filtres avancés</button></div>'+stats+'</div>'
 +'</div>';
}
function virtPaintPill(){
 // 0.914: selected-button CSS is the stable post-release highlight, independent of glider geometry.
 // 0.911: source of truth = actual navigation view (not the last tapped button).
 // Respect an active pointer gesture: only pointermove paints during the drag.
 if(virtPillGesture&&virtPillGesture.dragged)return;
 const current=(view==='albums'||view==='allalbums'||view==='album')?'albums':'artists';
 document.querySelectorAll('.virt-nav-pill').forEach(p=>{
  const gl=p.querySelector('.virt-pill-glider');
  const btn=p.querySelector(current==='artists'?'.virt-artist-button':'.virt-albums-button');
  if(!gl||!btn)return;
  p.querySelectorAll('[data-virt-target]').forEach(el=>{
   const selected=el===btn;
   el.setAttribute('aria-pressed',String(selected));
   el.classList.toggle('virt-selected',selected);
  });
  // 0.913: use stable layout offsets; getBoundingClientRect includes the current animated transform.
  const buttonWidth=btn.offsetWidth;
  const localX=current==='artists'
    ?btn.parentElement.offsetLeft+btn.offsetLeft
    :btn.offsetLeft;
  if(!p.clientWidth||!buttonWidth)return;
  gl.style.width=buttonWidth+'px';
  gl.style.transform='translate3d('+localX+'px,0,0)';
 });
}
async function virtUpdateStats(){
 updateVirtArtistControl();virtPaintPill();requestAnimationFrame(()=>requestAnimationFrame(virtPaintPill));virtSyncSortLabel();
 try{let r=await fetch('/api/library-visual-stats',{cache:'no-store'});if(!r.ok)return;let d=await r.json();const v=(id,n)=>{let e=document.getElementById(id);if(e)e.textContent=(n===undefined||n===null)?'—':Number(n).toLocaleString('fr-FR')};v('virtStatArtists',artistGrouping==='albumartist'?d.albumartists:d.artists);v('virtStatAlbums',d.albums);v('virtStatTracks',d.tracks);v('virtUnifiedStatArtists',artistGrouping==='albumartist'?d.albumartists:d.artists);v('virtUnifiedStatAlbums',d.albums);v('virtUnifiedStatTracks',d.tracks)}catch(e){}
}

let virtSearchTerm='';
// 0.919: one-tap return to the complete album wall from filtered results.
function virtAllAlbumsResetHTML(){
 return virtSearchNormalize(virtSearchTerm)?'<div class="virt-all-albums-reset"><button type="button" onclick="virtShowAllAlbums()">Voir tous les albums</button></div>':'';
}
function virtShowAllAlbums(){
 if(virtAlbumSearchTimer!==null){clearTimeout(virtAlbumSearchTimer);virtAlbumSearchTimer=null;}
 virtSearchTerm='';
 const inp=document.getElementById('virtSearchInput');if(inp)inp.value='';
 if(view==='allalbums')renderAllAlbums();
 else if(view==='albums')void allAlbums();
}

// 0.918: la vue Albums affiche les résultats pendant la saisie, comme Artistes.
// Un petit délai évite de reconstruire un grand mur de pochettes à chaque touche.
let virtAlbumSearchTimer=null;
function virtRefreshAlbumSearch(){
 if(view==='allalbums')renderAllAlbums();
 else if(view==='albums')renderArtistAlbums(false);
}
function virtOpenSearch(){const d=document.getElementById('virtSearchDialog');document.getElementById('virtSearchTitle').textContent=view==='artists'?'Rechercher un artiste':'Rechercher un album';const input=document.getElementById('virtSearchInput');input.value=virtSearchTerm;if(!d.open)d.showModal();input.focus();input.select()}
function virtCommitSearch(ev){
 if(ev)ev.preventDefault();
 if(virtAlbumSearchTimer!==null){clearTimeout(virtAlbumSearchTimer);virtAlbumSearchTimer=null;}
 const inp=document.getElementById('virtSearchInput');
 const term=inp?inp.value:'';
 document.getElementById('virtSearchDialog').close();
 if(view==='allalbums'||view==='albums'){
  virtSearchTerm=String(term||'');
  // Les résultats sont déjà visibles durant la saisie ; confirmation immédiate.
  virtRefreshAlbumSearch();
 }else virtFilterVisible(term);
 return false;
}
function virtFilterVisible(term){
 virtSearchTerm=String(term||'');
 // Album search works on albumRows via virtVisibleAlbumRows(), not card visibility.
 if(view==='albums'||view==='allalbums')return;
 const norm=virtSearchNormalize;
 const q=norm(virtSearchTerm);
 const byId=(view==='allalbums'||view==='albums')?new Map(albumRows.map(a=>[String(a.id),norm([a.title,a.artist_name,a.artist].filter(Boolean).join(' '))])):null;
 let shown=0;
 document.querySelectorAll('#content .artist-card,#content .album-card').forEach(el=>{
  let name=norm(el.textContent);
  if(byId&&el.classList.contains('album-card'))name=byId.get(String(el.dataset.albumId))||name;
  const matches=!q||name.includes(q);
  // Explicit display property wins over historical wall/list layout rules.
  if(matches){el.style.removeProperty('display');shown++}else el.style.setProperty('display','none','important');
 });
 document.querySelectorAll('#content .genre-section').forEach(section=>{
  section.style.display=[...section.querySelectorAll('.album-card')].some(el=>el.style.display!=='none')?'':'none';
 });
}
document.addEventListener('input',e=>{
 if(!e.target||e.target.id!=='virtSearchInput')return;
 if(virtAlbumSearchTimer!==null){clearTimeout(virtAlbumSearchTimer);virtAlbumSearchTimer=null;}
 if(view==='artists'){virtFilterVisible(e.target.value);return;}
 if(view==='albums'||view==='allalbums'){
  virtSearchTerm=String(e.target.value||'');
  virtAlbumSearchTimer=setTimeout(()=>{
   virtAlbumSearchTimer=null;
   if(view==='albums'||view==='allalbums')virtRefreshAlbumSearch();
  },120);
 }
});
document.addEventListener('DOMContentLoaded',()=>{document.body.classList.add('virt-900');virtSetCoverSize(virtCoverSize());virtSetCoverRatio(Math.round(virtCoverRatio()*100))});

let view='artists',artistId=null,artistName='',albumId=null,albumInfo=null,lastIndex=-1,lastState=null,artistCoverGeneration=Date.now();
let playlistPlayedPids=new Set(),playlistCurrentPid=null;
if(!localStorage.getItem('albumSortOfficialV1')){localStorage.setItem('albumSort','chrono');localStorage.setItem('albumSortOfficialV1','1')}
let sort=localStorage.getItem('albumSort')||'chrono';
let allAlbumMode=localStorage.getItem('allAlbumMode')||'alpha';
let artistRows=[],artistRowsCacheKey='',artistRowsCache=new Map(),albumRows=[],artistCoverObserver=null,sideMode='playlist',prefs=null,devOrientation='auto',artistGrouping='albumartist',artistViewMode='wall',albumViewMode='wall',lyricsIndex=-1,lyricsAlbumId='',lyricsAvailabilityKey='',lyricsAvailable=false,lyricsAvailabilitySequence=0,lyricsDisplaySequence=0,albumRenderGeneration=0,playingArtistId=null,playingArtistName='',gaplessCacheNoticeUntil=0,adaptiveMode='off',adaptiveArtKey='',adaptivePalette=null,filtersApplied=true,filtersActive=false,queuePurgeArmedUntil=0,queuePurgeTimer=null,playlistItems=[],playlistContext={id:'',name:'',dirty:false,count:0},savedPlaylists=[],playerVisualMode='cover',vuAnimStarted=false,vuPowerOn=true,vuColorFromCover=true,vuEnvelope=null,vuEnvelopeKey='',vuEnvelopeStatus='idle',vuEnvelopeLoading=false,vuStateStamp=0,vuStatePos=0,vuNeedleNowL=-57,vuNeedleNowR=-57;
const esc=s=>String(s??'').replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));const fmt=s=>{s=Math.max(0,Math.floor(Number(s)||0));return Math.floor(s/60)+':'+String(s%60).padStart(2,'0')};const fmtRate=n=>{n=Number(n)||0;if(!n)return '—';return (n%1000===0?(n/1000).toFixed(0):(n/1000).toFixed(1).replace('.',','))+' kHz'};function toastMsg(t){toast.textContent=t;toast.classList.add('show');setTimeout(()=>toast.classList.remove('show'),1900)}
function showVersion(){toastMsg('FredPlayer '+FP_VERSION)}
function clamp(v,a,b){return Math.max(a,Math.min(b,v))}
function rgbHex(r,g,b){return '#'+[r,g,b].map(v=>clamp(Math.round(v),0,255).toString(16).padStart(2,'0')).join('')}
function rgbHsl(r,g,b){r/=255;g/=255;b/=255;let mx=Math.max(r,g,b),mn=Math.min(r,g,b),h=0,s=0,l=(mx+mn)/2,d=mx-mn;if(d){s=l>.5?d/(2-mx-mn):d/(mx+mn);switch(mx){case r:h=(g-b)/d+(g<b?6:0);break;case g:h=(b-r)/d+2;break;default:h=(r-g)/d+4}h*=60}return [h,s*100,l*100]}
function hslRgb(h,s,l){h=((h%360)+360)%360;s=clamp(s,0,100)/100;l=clamp(l,0,100)/100;let c=(1-Math.abs(2*l-1))*s,x=c*(1-Math.abs((h/60)%2-1)),m=l-c/2,r=0,g=0,b=0;if(h<60){r=c;g=x}else if(h<120){r=x;g=c}else if(h<180){g=c;b=x}else if(h<240){g=x;b=c}else if(h<300){r=x;b=c}else{r=c;b=x}return [(r+m)*255,(g+m)*255,(b+m)*255]}
function tuneColor(rgb,kind){let [h,s,l]=rgbHsl(...rgb);if(kind==='bg'){s=s<7?0:clamp(s*.72,16,58);l=clamp(l*.42,8,24)}else if(kind==='panel'){s=s<7?0:clamp(s*.78,18,65);l=clamp(l*.55,14,30)}else{s=s<7?0:clamp(Math.max(s,52),52,88);l=clamp(l,42,62)}return rgbHex(...hslRgb(h,s,l))}
function applyPlayerPalette(pal){let r=document.documentElement,manualBg=(prefs&&prefs.player_bg)||(prefs&&prefs.background)||'#0b0c0e',manualPanel=(prefs&&prefs.player_panel)||'#121417',manualAccent=(prefs&&prefs.player_accent)||(prefs&&prefs.accent)||'#8b1e2d';let bg=manualBg,panel=manualPanel,accent=manualAccent,miniPanel=manualPanel,miniAccent=manualAccent;if(pal&&adaptiveMode==='full'){bg=pal.bg;panel=pal.panel;accent=pal.accent;miniPanel=pal.panel;miniAccent=pal.accent}else if(pal&&adaptiveMode==='bar'){miniPanel=pal.panel;miniAccent=pal.accent}r.style.setProperty('--player-bg',bg);r.style.setProperty('--player-panel',panel);r.style.setProperty('--player-accent',accent);r.style.setProperty('--adaptive-mini-panel',miniPanel);r.style.setProperty('--adaptive-mini-accent',miniAccent);if(document.body.classList.contains('fp-album-view'))r.style.setProperty('--accent',accent)}
async function dominantPaletteFromArt(src){if(!src)return null;return new Promise(resolve=>{let img=new Image();img.onload=()=>{try{let c=document.createElement('canvas'),ctx=c.getContext('2d',{willReadFrequently:true});c.width=48;c.height=48;ctx.drawImage(img,0,0,48,48);let d=ctx.getImageData(0,0,48,48).data,bins=new Map();for(let i=0;i<d.length;i+=4){if(d[i+3]<180)continue;let r=d[i],g=d[i+1],b=d[i+2],mx=Math.max(r,g,b),mn=Math.min(r,g,b);if(mx<18)continue;let qr=Math.min(255,Math.round(r/32)*32),qg=Math.min(255,Math.round(g/32)*32),qb=Math.min(255,Math.round(b/32)*32),key=qr+','+qg+','+qb;bins.set(key,(bins.get(key)||0)+1)}let arr=[...bins.entries()].map(([k,n])=>({rgb:k.split(',').map(Number),n})).sort((a,b)=>b.n-a.n).slice(0,18);if(!arr.length){resolve(null);return}let primary=arr[0].rgb;let accent=arr.map(x=>{let hsl=rgbHsl(...x.rgb);return {...x,s:hsl[1],l:hsl[2],score:x.n*(.35+hsl[1]/100)*(1-Math.abs(hsl[2]-52)/90)}}).filter(x=>x.l>20&&x.l<82).sort((a,b)=>b.score-a.score)[0]?.rgb||primary;let secondary=arr.find(x=>Math.hypot(x.rgb[0]-primary[0],x.rgb[1]-primary[1],x.rgb[2]-primary[2])>70)?.rgb||accent;resolve({bg:tuneColor(primary,'bg'),panel:tuneColor(secondary,'panel'),accent:tuneColor(accent,'accent')})}catch(e){resolve(null)}};img.onerror=()=>resolve(null);let raw=String(src||'');if(raw.startsWith('/')||raw.startsWith('data:')||raw.startsWith('blob:'))img.src=raw+(raw.includes('?')?'&':'?')+'v='+Date.now();else img.src='/api/art-proxy?url='+encodeURIComponent(raw)+'&v='+Date.now()})}
async function applyAdaptiveFromArt(src){if(adaptiveMode==='off'||!src){adaptiveArtKey='';adaptivePalette=null;applyPlayerPalette(null);return}if(src===adaptiveArtKey&&adaptivePalette){applyPlayerPalette(adaptivePalette);return}adaptiveArtKey=src;let pal=await dominantPaletteFromArt(src);if(src!==adaptiveArtKey)return;if(pal){adaptivePalette=pal;applyPlayerPalette(pal)}else{adaptivePalette=null;applyPlayerPalette(null)}}

async function loadPrefs(){prefs=await(await fetch('/api/ui-prefs',{cache:'no-store'})).json();adaptiveMode=(prefs.adaptive===true?'full':(['off','bar','full'].includes(prefs.adaptive)?prefs.adaptive:'off'));applyPlayerPalette(null);let r=document.documentElement;r.style.setProperty('--nav-bg',prefs.nav_bg||prefs.background||'#0b0c0e');r.style.setProperty('--nav-panel',prefs.nav_panel||'#17191d');r.style.setProperty('--nav-accent',prefs.nav_accent||prefs.accent||'#8b1e2d');r.style.setProperty('--bg',prefs.nav_bg||prefs.background||'#0b0c0e');r.style.setProperty('--accent',document.body.classList.contains('fp-album-view')?(prefs.player_accent||prefs.accent||'#8b1e2d'):(prefs.nav_accent||prefs.accent||'#8b1e2d'));devOrientation='auto';artistGrouping=prefs.artist_grouping||'albumartist';artistViewMode=prefs.artist_view_mode||'wall';if(!localStorage.getItem('artistWallDefaultAPK04')){artistViewMode='wall';localStorage.setItem('artistWallDefaultAPK04','1');fetch('/api/ui-prefs',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({artist_view_mode:'wall'})}).catch(()=>{})}albumViewMode=prefs.album_view_mode||'wall';applyDevOrientation();updateArtistGroupingChoice();updateArtistViewToggle();updateAlbumViewToggle();if(adaptiveMode!=='off'&&albumInfo&&albumInfo.art)applyAdaptiveFromArt(albumInfo.art)}
function applyDevOrientation(){devOrientation='auto';document.body.classList.remove('force-portrait','force-landscape');updateArtistViewToggle();updateAlbumViewToggle()}
function updateOrientationChoice(){let portrait=devOrientation==='portrait';let txt=portrait?'Passer en mode Paysage':'Passer en mode Portrait';let b=document.getElementById('orientationChoice');if(b)b.textContent=txt;let pb=document.getElementById('playerOrientationChoice');if(pb)pb.textContent=txt}
function closeVirtArtistMenu(){document.querySelectorAll('.virt-nav-pill').forEach(p=>p.classList.remove('menu-open'));document.querySelectorAll('.virt-artist-menu').forEach(m=>m.classList.remove('show'));document.querySelectorAll('.virt-artist-button').forEach(b=>b.setAttribute('aria-expanded','false'))}
// 0.909: a single tap navigates; a second tap on active Artists opens its mode menu.
function virtArtistPress(ev){
 if(virtPillIgnoreClick())return;
 if(view!=='artists'){closeVirtArtistMenu();virtSearchTerm='';artists();return}
 toggleVirtArtistMenu(ev);
}
function virtNavigateAlbums(){if(virtPillIgnoreClick())return;closeVirtArtistMenu();virtSearchTerm='';contextualAlbums()}
function virtUnifiedNavigateAlbums(){if(virtPillIgnoreClick())return;closeVirtArtistMenu();virtSearchTerm='';if(view!=='allalbums')void allAlbums();}
function virtOpenFilters(){if(virtPillIgnoreClick())return;closeVirtArtistMenu();window.location.href='/filters'}
function virtPillTargetAt(p,x){const a=p.querySelector('.virt-artist-button'),b=p.querySelector('.virt-albums-button');const mid=(a.getBoundingClientRect().right+b.getBoundingClientRect().left)/2;return x<mid?'artists':'albums'}
let virtPillSuppressUntil=0,virtPillGesture=null;
function virtPillIgnoreClick(){return Date.now()<virtPillSuppressUntil}
function virtPillGliderFollow(p,x){
 const g=p.querySelector('.virt-pill-glider');if(!g)return;
 const a=p.querySelector('.virt-artist-button').getBoundingClientRect(),b=p.querySelector('.virt-albums-button').getBoundingClientRect(),r=p.getBoundingClientRect();
 const w=g.getBoundingClientRect().width;
 const left=Math.max(a.left-r.left-p.clientLeft,Math.min(b.right-r.left-p.clientLeft-w,x-r.left-p.clientLeft-w/2));
 g.style.transition='none';g.style.transform='translateX('+left+'px)';
}
document.addEventListener('pointerdown',ev=>{
 const p=ev.target.closest?.('.virt-nav-pill');if(!p||ev.target.closest('.virt-artist-menu')||ev.button!==0)return;
 virtPillGesture={id:ev.pointerId,p,startX:ev.clientX,startY:ev.clientY,dragged:false};
},{passive:true});
document.addEventListener('pointermove',ev=>{
 const g=virtPillGesture;if(!g||g.id!==ev.pointerId)return;
 const dx=ev.clientX-g.startX,dy=ev.clientY-g.startY;
 if(!g.dragged&&Math.abs(dx)>9&&Math.abs(dx)>Math.abs(dy)*1.2){g.dragged=true;closeVirtArtistMenu();g.p.classList.add('virt-pill-dragging')}
 if(g.dragged)virtPillGliderFollow(g.p,ev.clientX);
},{passive:true});
document.addEventListener('pointerup',ev=>{
 const g=virtPillGesture;if(!g||g.id!==ev.pointerId)return;virtPillGesture=null;
 g.p.classList.remove('virt-pill-dragging');
 if(!g.dragged)return;
 virtPillSuppressUntil=Date.now()+600;
 const destination=virtPillTargetAt(g.p,ev.clientX),current=view==='artists'?'artists':'albums';
 const gl=g.p.querySelector('.virt-pill-glider');if(gl)gl.style.transition='transform .18s ease,width .18s ease';
 if(destination===current){virtPaintPill();return}
 virtSearchTerm='';if(destination==='artists')artists();else if(g.p.closest('.virt-unified-nav')){if(view!=='allalbums')void allAlbums();}else contextualAlbums();
},{passive:true});
document.addEventListener('pointercancel',()=>{if(virtPillGesture){virtPillGesture.p.classList.remove('virt-pill-dragging');virtPillGesture=null;virtPaintPill()}});
window.addEventListener('resize',()=>requestAnimationFrame(virtPaintPill));
function toggleVirtArtistMenu(ev){if(ev)ev.stopPropagation();const control=ev?.currentTarget?.closest('.virt-artist-control');const menu=control?.querySelector('.virt-artist-menu');if(!menu)return;const opening=!menu.classList.contains('show');closeVirtArtistMenu();closeQuickSources();if(opening){control.closest('.virt-nav-pill')?.classList.add('menu-open');menu.classList.add('show');control.querySelector('button').setAttribute('aria-expanded','true')}updateVirtArtistControl()}
function updateVirtArtistControl(){document.querySelectorAll('.virt-artist-menu [data-group]').forEach(b=>{const yes=b.dataset.group===artistGrouping;b.classList.toggle('on',yes);b.textContent=(yes?'✓  ':'')+(b.dataset.group==='artist'?'Artistes':'Artistes de l’album');b.setAttribute('aria-current',yes?'true':'false')})}
document.addEventListener('click',e=>{if(!e.target.closest('.virt-artist-control'))closeVirtArtistMenu()});
document.addEventListener('keydown',e=>{if(e.key==='Escape')closeVirtArtistMenu()});
function updateArtistGroupingChoice(){let nav=document.getElementById('artistGroupingNav');if(nav){nav.textContent='Artistes';nav.title=artistGrouping==='albumartist'?'Artistes de l’album — changer depuis le menu de source':'Artistes — changer depuis le menu de source';}let txt=artistGrouping==='albumartist'?'Tu préfères voir tes artistes directement ? Clique ici…':'Revenir à Artiste de l’album';let b=document.getElementById('artistGroupingChoice');if(b)b.textContent=txt;let pb=document.getElementById('playerArtistGroupingChoice');if(pb)pb.textContent=txt;updateVirtArtistControl()}
async function syncSettingsLibraryLabels(){try{let src=await fetch('/api/library-source',{cache:'no-store'}).then(r=>r.json());let name=src.name||'Bibliothèque';document.querySelectorAll('.settings-library').forEach(x=>x.textContent=name);document.querySelectorAll('.player-settings-library').forEach(x=>x.textContent='Bibliothèque : '+name)}catch(e){}}
async function toggleArtistGrouping(){artistGrouping=artistGrouping==='albumartist'?'artist':'albumartist';settingsMenu.classList.remove('show');await fetch('/api/ui-prefs',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({artist_grouping:artistGrouping})});artistCoverGeneration=Date.now();artistRows=[];artistRowsCacheKey='';artistRowsCache.clear();albumRows=[];albumInfo=null;artistId=null;albumId=null;updateArtistGroupingChoice();await artists();toastMsg(artistGrouping==='albumartist'?'Classement : Artiste de l’album':'Classement : Artiste')}

function openSettings(ev){
    if(ev)ev.stopPropagation();
    settingsMenu.classList.toggle('show');
    updateOrientationChoice();updateArtistGroupingChoice();syncSettingsLibraryLabels();
}
async function refreshLibrary(opts={}){
    settingsMenu.classList.remove('show');
    if(window._fpLibraryRefreshing)return;
    window._fpLibraryRefreshing=true;
    const fromPull=!!opts.fromPull;
    toastMsg(fromPull?'Je rafraîchis la bibliothèque en arrière-plan…':'Rafraîchissement de la bibliothèque…');
    try{
        let r=await fetch('/api/refresh-library',{
            method:'POST',headers:{'Content-Type':'application/json'},
            body:JSON.stringify({incremental:fromPull})
        });
        if(!r.ok)throw new Error('refresh');
        let d=await r.json();
        // Pendant toute l'attente, on ne touche PAS aux tableaux déjà affichés :
        // lecture, navigation et pochettes restent utilisables.
        if(d.smb_scan){
            const started=Date.now();
            while(true){
                await new Promise(resolve=>setTimeout(resolve,700));
                let st=await fetch('/api/smb-status',{cache:'no-store'}).then(x=>x.json());
                if(st.error)throw new Error(st.error);if(!st.scanning)break;
                if(Date.now()-started>10*60*1000)throw new Error('timeout');
            }
        }else if(d.local_scan){
            const started=Date.now();
            while(true){
                await new Promise(resolve=>setTimeout(resolve,700));
                let st=await fetch('/api/local-status',{cache:'no-store'}).then(x=>x.json());
                if(st.error)throw new Error(st.error);if(!st.scanning)break;
                if(Date.now()-started>10*60*1000)throw new Error('timeout');
            }
        }else if(d.background_refresh){
            const started=Date.now();
            while(true){
                await new Promise(resolve=>setTimeout(resolve,550));
                let st=await fetch('/api/library-refresh-status',{cache:'no-store'}).then(x=>x.json());
                if(st.error)throw new Error(st.error);if(!st.refreshing)break;
                if(Date.now()-started>10*60*1000)throw new Error('timeout');
            }
        }
        // Publication douce : vider seulement les caches JS, puis rafraîchir la vue
        // où l'utilisateur se trouve ENCORE. S'il est parti écouter un album, on le laisse tranquille.
        artistRowsCache.clear();artistRowsCacheKey='';
        if(view==='artists'){
            let effectiveGrouping=artistGrouping;
            let cacheKey=effectiveGrouping+'|'+(filtersApplied?'1':'0')+'|'+(filtersActive?'1':'0');
            let rows=await fetch('/api/artists?group='+encodeURIComponent(effectiveGrouping)+filterQuery(),{cache:'no-store'}).then(x=>x.json());
            if(view==='artists'){artistRows=rows;artistRowsCacheKey=cacheKey;artistRowsCache.set(cacheKey,rows);renderArtists()}
        }else if(view==='albums'&&artistId){
            const keepId=artistId,keepName=artistName,gen=++albumRenderGeneration;
            let rows=await fetch('/api/albums?artist_id='+encodeURIComponent(keepId)+'&sort='+encodeURIComponent(sort)+filterQuery(),{cache:'no-store'}).then(x=>x.json());
            if(view==='albums'&&artistId===keepId&&gen===albumRenderGeneration){albumRows=rows.filter(x=>! /\s*all\s+albums?\s*/i.test((x.title||'').replace(/[()\[\]_-]+/g,' ').trim()));renderArtistAlbums(true,gen);setHeaderBrand(keepName||'FredPlayer')}
        }else if(view==='allalbums'){
            let apiSort=allAlbumMode==='chrono'?'chrono':(allAlbumMode==='genres'?'genres':'alpha');
            let rows=await fetch('/api/all-albums?sort='+encodeURIComponent(apiSort)+filterQuery(),{cache:'no-store'}).then(x=>x.json());
            if(view==='allalbums'){albumRows=rows;renderAllAlbums()}
        }
        toastMsg('Bibliothèque rafraîchie.');
    }catch(e){
        toastMsg('Impossible de rafraîchir la bibliothèque.');
    }finally{
        window._fpLibraryRefreshing=false;
    }
}
async function switchOrientation(){devOrientation=devOrientation==='portrait'?'landscape':'portrait';applyDevOrientation();settingsMenu.classList.remove('show');await fetch('/api/ui-prefs',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({dev_orientation:devOrientation})});if(view==='artists'&&artistRows.length)renderArtists();toastMsg(devOrientation==='portrait'?'Mode Portrait':'Mode Paysage')}
window.addEventListener('pageshow',()=>{loadPrefs().catch(()=>{})});
// 0.965-10: the playing view has two independent DOM layouts. Rebuild the
// presentation on rotation only when its portrait/landscape layout differs;
// playback, queue and engine remain untouched.
let virt96510OrientationTimer=null;
function virt96510SyncPlayerOrientation(){
 if(view!=='album')return;
 const wantsPortrait=window.matchMedia('(max-width:700px) and (orientation:portrait)').matches
  &&!document.body.classList.contains('force-landscape');
 const hasPortrait=!!document.querySelector('#content>.virt9651-player');
 if(wantsPortrait===hasPortrait)return;
 renderAlbum();
}
function virt96510SchedulePlayerOrientation(){
 clearTimeout(virt96510OrientationTimer);
 virt96510OrientationTimer=setTimeout(virt96510SyncPlayerOrientation,180);
}
window.addEventListener('orientationchange',virt96510SchedulePlayerOrientation);
window.addEventListener('resize',virt96510SchedulePlayerOrientation);

window.addEventListener('orientationchange',()=>{setTimeout(()=>{if(view==='artists'&&artistRows.length)renderArtists();else if(view==='allalbums'&&albumRows.length)renderAllAlbums();else{updateArtistViewToggle();updateAlbumViewToggle()}},120)});window.addEventListener('resize',()=>{clearTimeout(window._fpArtistResize);window._fpArtistResize=setTimeout(()=>{if(view==='artists'&&artistRows.length)renderArtists();else if(view==='allalbums'&&albumRows.length)renderAllAlbums();else{updateArtistViewToggle();updateAlbumViewToggle()}},140)});
document.addEventListener('click',e=>{let s=document.getElementById('settingsMenu');if(s&&!e.target.closest('.settings-wrap'))s.classList.remove('show');let p=document.getElementById('playerSettingsMenu');if(p&&!e.target.closest('.player-settings-wrap'))p.classList.remove('show')})

// APK_042 — tirer vers le bas : rafraîchissement réellement en arrière-plan.
// Le geste n'est actif qu'en haut des vues Artistes / Albums afin de ne pas
// perturber le défilement normal ni la vue Lecture.
let pullRefreshStartY=null,pullRefreshStartX=null,pullRefreshArmed=false;
function pullRefreshAllowed(){
    if(!['artists','albums','allalbums'].includes(view)||window._fpLibraryRefreshing)return false;
    const se=document.scrollingElement||document.documentElement;
    return Math.max(0,se?se.scrollTop:0)<=2 && Math.max(0,content?content.scrollTop:0)<=2;
}
function pullRefreshHint(show,armed=false){
    let h=document.getElementById('pullRefreshHint');
    if(!h&&show){
        h=document.createElement('div');h.id='pullRefreshHint';
        h.style.cssText='position:fixed;z-index:9999;top:12px;left:50%;transform:translateX(-50%);padding:8px 13px;border-radius:999px;background:var(--nav-panel,#17191d);color:#fff;font-size:.88rem;font-weight:700;box-shadow:0 4px 16px rgba(0,0,0,.35);pointer-events:none;transition:opacity .12s ease;';
        document.body.appendChild(h);
    }
    if(!h)return;
    h.textContent=armed?'↻ Relâche pour rafraîchir':'↓ Tire pour rafraîchir';
    h.style.opacity=show?'1':'0';
    if(!show)setTimeout(()=>{if(h&&h.style.opacity==='0')h.remove()},160);
}
content.addEventListener('touchstart',e=>{
    if(e.touches.length!==1||!pullRefreshAllowed()){pullRefreshStartY=null;pullRefreshArmed=false;return}
    pullRefreshStartY=e.touches[0].clientY;pullRefreshStartX=e.touches[0].clientX;pullRefreshArmed=false;
},{passive:true});
content.addEventListener('touchmove',e=>{
    if(pullRefreshStartY===null||e.touches.length!==1)return;
    const dy=e.touches[0].clientY-pullRefreshStartY,dx=Math.abs(e.touches[0].clientX-pullRefreshStartX);
    if(dy<0||dx>70){pullRefreshStartY=null;pullRefreshArmed=false;pullRefreshHint(false);return}
    if(dy>24)pullRefreshHint(true,dy>=88);
    pullRefreshArmed=dy>=88;
},{passive:true});
content.addEventListener('touchend',()=>{
    const fire=pullRefreshArmed&&pullRefreshStartY!==null&&pullRefreshAllowed();
    pullRefreshStartY=null;pullRefreshStartX=null;pullRefreshArmed=false;pullRefreshHint(false);
    if(fire)refreshLibrary({preserveView:true,fromPull:true});
},{passive:true});
content.addEventListener('touchcancel',()=>{pullRefreshStartY=null;pullRefreshStartX=null;pullRefreshArmed=false;pullRefreshHint(false)},{passive:true});
function filtersSoon(){toastMsg('Filtres : bientôt dans le bloc Lecture.')}
// Quick source navigation changes only the catalog. Never changes the audio destination.
let quickSourceFingerprint='';
function closeQuickSources(){
 document.querySelectorAll('.quick-source-menu').forEach(menu=>menu.classList.remove('show'));
 document.querySelectorAll('.source-title').forEach(btn=>btn.setAttribute('aria-expanded','false'));
}
async function toggleQuickSources(ev){
 if(ev)ev.stopPropagation();
 const btn=ev?.currentTarget||document.getElementById('brand');
 const menu=btn?.closest('.virt-source-control')?.querySelector('.quick-source-menu')||document.getElementById('quickSourceMenu');
 if(!menu||!btn)return;
 const opening=!menu.classList.contains('show');
 closeQuickSources();
 if(opening){await loadQuickSources(menu);menu.classList.add('show');btn.setAttribute('aria-expanded','true')}
}
document.addEventListener('click',e=>{if(!e.target.closest('.head-identity,.virt-source-control'))closeQuickSources()});
document.addEventListener('keydown',e=>{if(e.key==='Escape')closeQuickSources()});
// Catalog navigation remains independent of the active audio renderer and playback.
async function loadQuickSources(el=document.getElementById('quickSourceMenu')){
 if(!el)return;
 try{
  const d=await fetch('/api/upnp-devices',{cache:'no-store'}).then(r=>r.json());
  const choices=[];
  (d.local?.libraries||[]).forEach(x=>choices.push({key:'local:'+x.uri,label:'Locale · '+x.name}));
  if(d.smb?.server&&d.smb?.share)choices.push({key:'smb',label:'SMB · '+(d.smb.name||d.smb.share)});
  (d.servers||[]).forEach(x=>choices.push({key:'upnp:'+encodeURIComponent((x.udn||x.location||'')),label:'UPnP · '+(x.name||'Serveur')}));
  const active=d.source_type==='local'?'local:'+(d.local?.uri||''):d.source_type==='smb'?'smb':'upnp:'+encodeURIComponent((d.selected_server?.udn||d.selected_server?.location||''));
  const signature=JSON.stringify({choices,active});
  if(signature!==el.dataset.quickSourceFingerprint){
   el.replaceChildren();
   const current=choices.find(c=>c.key===active);
   const title=document.createElement('div');title.className='quick-source-section';title.textContent=current?current.label:'Source active';el.appendChild(title);
   const sep=document.createElement('div');sep.className='quick-source-separator';el.appendChild(sep);
   const others=document.createElement('div');others.className='quick-source-section';others.textContent='Autres sources';el.appendChild(others);
   const otherChoices=choices.filter(c=>c.key!==active);
   if(!otherChoices.length){const empty=document.createElement('div');empty.className='quick-source-empty';empty.textContent='Aucune autre source disponible';el.appendChild(empty)}
   for(const c of otherChoices){const button=document.createElement('button');button.type='button';button.className='quick-source-item';button.textContent=c.label;button.addEventListener('click',()=>quickSwitchSource(c.key));el.appendChild(button)}
   el.dataset.quickSourceFingerprint=signature;
  }
 }catch(e){console.warn('[Sources rapides]',e)}
}
async function chooseArtistGrouping(group){
 if(group!=='artist'&&group!=='albumartist')return;
 closeQuickSources();closeVirtArtistMenu();
 if(artistGrouping===group){await artists();return}
 artistGrouping=group;
 try{const response=await fetch('/api/ui-prefs',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({artist_grouping:group})});if(!response.ok)throw Error('préférence non enregistrée')}
 catch(err){toastMsg('Impossible de mémoriser le classement : '+err.message)}
 artistCoverGeneration=Date.now();artistRows=[];artistRowsCacheKey='';artistRowsCache.clear();albumRows=[];albumInfo=null;artistId=null;albumId=null;
 quickSourceFingerprint='';document.querySelectorAll('.quick-source-menu').forEach(el=>delete el.dataset.quickSourceFingerprint);updateArtistGroupingChoice();
 await artists();
 toastMsg(group==='albumartist'?'Vue : Artistes de l’album':'Vue : Artistes');
}
async function quickSwitchSource(key){
 if(!key)return;
 closeQuickSources();
 try{
  let path='',body={};
  if(key.startsWith('local:')){path='/api/local-select';body={uri:key.slice(6)}}
  else if(key==='smb'){path='/api/source-reactivate';body={type:'smb'}}
  else if(key.startsWith('upnp:')){path='/api/upnp-select';body={kind:'server',ident:decodeURIComponent(key.slice(5))}}
  else return;
  let r=await fetch(path,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
  if(!r.ok)throw Error((await r.text()).slice(0,180));
  window.location.href='/';
 }catch(e){toastMsg('Changement de bibliothèque impossible');await loadQuickSources()}
}
setTimeout(loadQuickSources,250);
function setHeaderBrand(t){
 const b=document.getElementById('brand');if(!b)return;
 const live=view==='album';
 b.textContent=document.body.classList.contains('fp-album-view')?(t||'Artiste'):'Virtuoso ▾';
 b.title=live?'Discographie de '+(t||'cet artiste'):(document.body.classList.contains('fp-album-view')?'Artiste : '+(t||''):'Bibliothèque : '+(t||'Bibliothèque')+' — choisir une source');
 b.onclick=live?()=>virt9651HeaderDiscography():toggleQuickSources;
 b.setAttribute('aria-label',live?'Afficher ou fermer la discographie de cet artiste':'Choisir une source musicale');
 if(live){b.removeAttribute('aria-haspopup');b.removeAttribute('aria-controls');b.removeAttribute('aria-expanded')}
 else{b.setAttribute('aria-haspopup','true');b.setAttribute('aria-controls','quickSourceMenu');b.setAttribute('aria-expanded','false')}
}
function setHeaderAlbum(t){let h=document.getElementById('headAlbum');if(h)h.textContent=t||''}
function setMainViewClass(kind){if(mp3fQualityPopup)closeAudioQuality(false);if(mp3fCastPopup)closeCastDestinations();virt14RestoreContextControls();if(virtLowerAnchor&&virtLowerView!==view)virtCloseLowerPanel();{const v=document.getElementById('mpf3-volume'),slot=document.getElementById('virtUnifiedVolume');if(v&&slot&&v.parentElement!==slot)slot.appendChild(v)}document.body.classList.remove('virt9651-phone','virt9651-preview');document.body.classList.remove('fp-library-navigation','fp-album-view','fp-playlist-view','fp-artist-albums-view','fp-all-albums-view','fp-generic-header','artist-portrait-wall','artist-portrait-list','album-portrait-wall','album-portrait-list','player-scroll-compact');if(kind==='artists'||kind==='allalbums'||kind==='artist-albums')document.body.classList.add('fp-library-navigation');if(kind==='album')document.body.classList.add('fp-album-view');document.body.classList.toggle('virt14-consult',view==='album-preview');document.body.classList.toggle('virt14-live',virt15LiveView());document.body.classList.toggle('virt15-catalogue-live',view==='album');if(kind==='playlist')document.body.classList.add('fp-playlist-view');if(kind==='artist-albums')document.body.classList.add('fp-artist-albums-view');if(kind==='allalbums')document.body.classList.add('fp-all-albums-view');if(kind==='artists'||kind==='allalbums')document.body.classList.add('fp-generic-header');if(view!=='album-preview')virt14PlaceContextControls();else{virt15ArrangePlaybackControls(false);virt14SyncContext(lastState)}if(prefs){document.documentElement.style.setProperty('--accent',kind==='album'?(prefs.player_accent||prefs.accent||'#8b1e2d'):(prefs.nav_accent||prefs.accent||'#8b1e2d'));}setTimeout(()=>{updateArtistViewToggle();updateAlbumViewToggle();virtPaintPill()},0)}
function openPlayerSettings(ev){if(ev)ev.stopPropagation();let m=document.getElementById('playerSettingsMenu');if(m)m.classList.toggle('show');updateOrientationChoice();updateArtistGroupingChoice();syncSettingsLibraryLabels()}
function closePlayerSettings(){let m=document.getElementById('playerSettingsMenu');if(m)m.classList.remove('show')}
function setupArtistCoverObserver(){if(artistCoverObserver)artistCoverObserver.disconnect();artistCoverObserver=new IntersectionObserver(entries=>{for(const e of entries){if(!e.isIntersecting)continue;const img=e.target;artistCoverObserver.unobserve(img);const i=Number(img.dataset.index),x=artistRows[i];if(x)img.src='/api/artist-cover?id='+encodeURIComponent(x.id)+'&sort='+encodeURIComponent(sort)+'&v='+artistCoverGeneration}},{root:null,rootMargin:'500px 0px',threshold:.01});document.querySelectorAll('img.artist-cover').forEach(img=>artistCoverObserver.observe(img))}
function navState(which){document.querySelectorAll('.top-center .navbtn[data-nav]').forEach(b=>b.classList.toggle('on',b.dataset.nav===which));virtSyncSortLabel();requestAnimationFrame(virtPaintPill);updateAlbumSortButton();updateFilterQuickToggle()}
function isPortraitArtistsLayout(){return !!(window.matchMedia&&window.matchMedia('(orientation: portrait)').matches)}
function updateArtistViewToggle(){let b=document.getElementById('artistViewToggle');if(!b)return;let show=view==='artists';b.style.display=show?'inline-flex':'none';if(!show)return;let wall=artistViewMode==='wall';b.innerHTML=wall?'<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M5 7h14M5 12h14M5 17h14" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"/></svg>':'<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="4" y="4" width="6" height="6" rx="1" fill="currentColor"/><rect x="14" y="4" width="6" height="6" rx="1" fill="currentColor"/><rect x="4" y="14" width="6" height="6" rx="1" fill="currentColor"/><rect x="14" y="14" width="6" height="6" rx="1" fill="currentColor"/></svg>';b.title=wall?'Mode Liste':'Mode Mur';b.setAttribute('aria-label',b.title)}
function updateAlbumViewToggle(){let b=document.getElementById('albumViewToggle');if(!b)return;let show=view==='allalbums';b.style.display=show?'inline-flex':'none';if(!show)return;let wall=albumViewMode==='wall';b.innerHTML=wall?'<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M5 7h14M5 12h14M5 17h14" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"/></svg>':'<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="4" y="4" width="6" height="6" rx="1" fill="currentColor"/><rect x="14" y="4" width="6" height="6" rx="1" fill="currentColor"/><rect x="4" y="14" width="6" height="6" rx="1" fill="currentColor"/><rect x="14" y="14" width="6" height="6" rx="1" fill="currentColor"/></svg>';b.title=wall?'Mode Liste':'Mode Mur';b.setAttribute('aria-label',b.title)}
async function toggleAlbumView(){albumViewMode=albumViewMode==='wall'?'list':'wall';await fetch('/api/ui-prefs',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({album_view_mode:albumViewMode})});renderAllAlbums()}
function updateFilterQuickToggle(){let b=document.getElementById('filterQuickToggle');if(!b)return;b.classList.toggle('show',!!filtersActive);b.classList.toggle('off',!filtersApplied);if(!filtersActive)return;let label=filtersApplied?'Défiltrer':'Refiltrer';b.title=label;b.setAttribute('aria-label',label)}
async function refreshFilterState(){try{let d=await fetch('/api/filters',{cache:'no-store'}).then(r=>r.json());filtersActive=Array.isArray(d.filters)&&d.filters.length>0}catch(e){filtersActive=false}updateFilterQuickToggle()}
function filterToggleHTML(){return ''}
async function toggleFiltersView(ev){if(ev){ev.preventDefault();ev.stopPropagation()}if(!filtersActive)return;filtersApplied=!filtersApplied;updateFilterQuickToggle();if(view==='artists'){await artists();return}if(view==='albums'&&artistId){await albums(artistId,artistName);return}if(view==='allalbums'){await allAlbums();return}}
function filterQuery(){return filtersApplied?'':'&filters=0'}
function renderArtists(){document.body.classList.remove('artist-portrait-wall','artist-portrait-list');document.body.classList.add(artistViewMode==='list'?'artist-portrait-list':'artist-portrait-wall');const ft=filterToggleHTML()+virtLibraryTools();virtSetCoverSize(virtCoverSize());virtSetCoverRatio(Math.round(virtCoverRatio()*100));artistRows.sort((a,b)=>(a.title||'').localeCompare(b.title||'',undefined,{sensitivity:'base'})*(localStorage.getItem('virtuoso912.artists.sort-direction')==='desc'?-1:1));if(artistViewMode==='list'){content.innerHTML=ft+'<div class="artist-list">'+artistRows.map((x,i)=>`<div class="artist-row artist-card" data-index="${i}"><img class="artist-list-thumb artist-cover" data-index="${i}" src="data:image/svg+xml,%3Csvg xmlns=%22http://www.w3.org/2000/svg%22 width=%22300%22 height=%22300%22%3E%3Crect width=%22100%25%22 height=%22100%25%22 fill=%22%2317191d%22/%3E%3C/svg%3E"><div class="artist-list-name">${esc(x.title)}</div></div>`).join('')+'</div>'}else{content.innerHTML=ft+'<div class="grid">'+artistRows.map((x,i)=>`<div class="card artist-card" data-index="${i}"><img class="thumb artist-cover" data-index="${i}" src="data:image/svg+xml,%3Csvg xmlns=%22http://www.w3.org/2000/svg%22 width=%22300%22 height=%22300%22%3E%3Crect width=%22100%25%22 height=%22100%25%22 fill=%22%2317191d%22/%3E%3C/svg%3E"><div class="ct">${esc(x.title)}</div></div>`).join('')+'</div>'}setupArtistCoverObserver();updateArtistViewToggle();updateAlbumViewToggle();virtUpdateStats();virtFilterVisible(virtSearchTerm);requestAnimationFrame(()=>requestAnimationFrame(virtPaintPill))}
async function toggleArtistView(){artistViewMode=artistViewMode==='list'?'wall':'list';await fetch('/api/ui-prefs',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({artist_view_mode:artistViewMode})});renderArtists()}
let initialScanTimer=null;
function stopInitialScanCounter(){if(initialScanTimer){clearInterval(initialScanTimer);initialScanTimer=null}}
function startInitialScanCounter(sourceType=''){
  stopInitialScanCounter();
  const tick=async()=>{
    const el=document.getElementById('scanCounter');if(!el){stopInitialScanCounter();return}
    try{
      if(sourceType==='smb'){
        const st=await fetch('/api/smb-status',{cache:'no-store'}).then(r=>r.json());
        const n=Number(st.audio_seen||st.tracks||0),f=Number(st.files_seen||0);
        el.textContent=n.toLocaleString('fr-FR')+' piste'+(n>1?'s':'')+' détectée'+(n>1?'s':'')+(st.current?' • '+st.current:'');
        const bar=document.getElementById('scanProgressBar');if(bar){bar.style.width='32%';bar.classList.add('indeterminate')}
        return;
      }
      const d=await fetch('/api/library-refresh-status',{cache:'no-store'}).then(r=>r.json());
      const pr=d.initial_scan_progress||{};
      const n=Number(pr.tracks_done)||0,a=Number(pr.albums_done)||0,t=Number(pr.albums_total)||0;
      if(n>0)el.textContent=n.toLocaleString('fr-FR')+' piste'+(n>1?'s':'')+' analysée'+(n>1?'s':'')+(t?' • '+a+' / '+t+' albums':'');
      else if(t)el.textContent=a+' / '+t+' albums • préparation des pistes…';
      else el.textContent='Préparation du scan…';
      const bar=document.getElementById('scanProgressBar');if(bar)bar.style.width=(t?Math.min(100,100*a/Math.max(1,t)):6)+'%';
    }catch(e){}
  };
  tick();initialScanTimer=setInterval(tick,350);
}
async function artists(){const presentation=++virtPresentationGeneration;
    view='artists';setMainViewClass('artists');
    let src=await fetch('/api/library-source',{cache:'no-store'}).then(r=>r.json()).catch(()=>({name:'FredPlayer',key:'',generation:0,type:'upnp'}));
    if(presentation!==virtPresentationGeneration)return;setHeaderBrand(src.name||'FredPlayer');setHeaderAlbum('');artistId=null;albumId=null;bottomnav.style.display='none';
    await refreshFilterState();if(presentation!==virtPresentationGeneration)return;
    let effectiveGrouping=artistGrouping;
    let sourceStamp=(src.key||src.type||'source')+'|'+String(src.generation||0);
    let cacheKey=sourceStamp+'|'+effectiveGrouping+'|'+(filtersApplied?'1':'0')+'|'+(filtersActive?'1':'0');
    crumb.textContent=effectiveGrouping==='albumartist'?'Artistes de l’album':'Artistes';navState('artists');
    if(artistRowsCache.has(cacheKey)){artistRows=artistRowsCache.get(cacheKey);artistRowsCacheKey=cacheKey;renderArtists();return}
    if(artistRows.length&&artistRowsCacheKey===cacheKey){artistRowsCache.set(cacheKey,artistRows);renderArtists();return}

    const waitHtml='<div class="cs fp-library-wait fp-first-scan"><div class="scan-orbit"><span class="spin"></span><span class="scan-note">♫</span></div><div class="scan-panel"><div class="scan-title">Je scanne ta bibliothèque…</div><div class="scan-sub">Le scan continue en arrière-plan : tu peux changer de vue ou lancer une lecture.</div><div id="scanCounter" class="scan-counter">Préparation du scan…</div><div class="scan-progress-track"><div id="scanProgressBar" class="scan-progress-bar"></div></div><div class="scan-hint">Le mur Artistes se rafraîchira automatiquement dès que l’index sera prêt.</div></div></div>';
    content.innerHTML=waitHtml;startInitialScanCounter(src.type||'');
    try{
        let rows=await fetch('/api/artists?group='+encodeURIComponent(effectiveGrouping)+filterQuery(),{cache:'no-store'}).then(r=>r.json());
        if(presentation!==virtPresentationGeneration)return;
        // Un catalogue déjà présent reste utilisable pendant un rescan SMB.
        if(Array.isArray(rows)&&rows.length){
            artistRows=rows;artistRowsCacheKey=cacheKey;artistRowsCache.set(cacheKey,rows);renderArtists();return;
        }
        // APK_043 : ne jamais mettre en cache un tableau vide pendant un scan SMB.
        // Le scan appartient au moteur, pas à la vue : quitter Artistes ne l'arrête pas.
        if((src.type==='smb'&&src.smb&&src.smb.scanning)||(src.type==='local'&&src.local&&src.local.scanning)){
            while(true){
                await new Promise(resolve=>setTimeout(resolve,650));
                let st=await fetch(src.type==='smb'?'/api/smb-status':'/api/local-status',{cache:'no-store'}).then(r=>r.json());
                if(st.error)throw new Error(st.error);
                if(!st.scanning)break;
                let counter=document.getElementById('scanCounter');
                if(counter&&src.type==='local'){
                    let n=Number(st.audio_seen||st.published||0), reused=Number(st.reused||0);
                    counter.textContent='Je scanne en arrière-plan : '+n+' piste(s) détectée(s)'+(reused?' · '+reused+' réutilisée(s)':'')+'…';
                }
                if(view!=='artists'||presentation!==virtPresentationGeneration)return;
            }
            if(view!=='artists'||presentation!==virtPresentationGeneration)return;
            src=await fetch('/api/library-source',{cache:'no-store'}).then(r=>r.json());
            sourceStamp=(src.key||src.type||'source')+'|'+String(src.generation||0);
            cacheKey=sourceStamp+'|'+effectiveGrouping+'|'+(filtersApplied?'1':'0')+'|'+(filtersActive?'1':'0');
            rows=await fetch('/api/artists?group='+encodeURIComponent(effectiveGrouping)+filterQuery(),{cache:'no-store'}).then(r=>r.json());
            if(src.type==='local')toastMsg('Le scan est fini. La bibliothèque est à jour.');
        }
        if(view!=='artists'||presentation!==virtPresentationGeneration)return;
        artistRows=Array.isArray(rows)?rows:[];
        artistRowsCacheKey=cacheKey;
        if(artistRows.length)artistRowsCache.set(cacheKey,artistRows);
        if(artistRows.length)renderArtists();
        else content.innerHTML='<div class="cs">Aucun artiste trouvé dans cette bibliothèque.</div>';
    }finally{stopInitialScanCounter()}
}
async function albums(id,name){++virtPresentationGeneration;view='albums';setMainViewClass('artist-albums');setHeaderBrand(name||'FredPlayer');setHeaderAlbum('');artistId=id;artistName=name;albumId=null;bottomnav.style.display='none';crumb.textContent='';navState('albums');await refreshFilterState();const gen=++albumRenderGeneration;content.innerHTML='<div class="cs">Chargement des albums…</div>';try{let resp=await fetch('/api/albums?artist_id='+encodeURIComponent(id)+'&sort='+encodeURIComponent(sort)+filterQuery(),{cache:'no-store'});let data=await resp.json();if(!resp.ok)throw new Error(data.error||('HTTP '+resp.status));if(gen!==albumRenderGeneration||view!=='albums'||artistId!==id)return;let rows=data;albumRows=rows.filter(x=>!/\s*all\s+albums?\s*/i.test((x.title||'').replace(/[()\[\]_-]+/g,' ').trim()));if(albumRows.length===1){await openAlbum(albumRows[0].id);return}renderArtistAlbums(true,gen)}catch(e){if(gen===albumRenderGeneration&&view==='albums'&&artistId===id)content.innerHTML='<div class="cs">Erreur albums : '+esc(String(e&&e.message||e))+'</div>';console.error('Chargement albums:',e)}}
function updateAlbumSortButton(){}
function sortGlyph(){return '<svg class="sort-glyph" viewBox="0 0 16 16" aria-hidden="true"><path d="M5 13V3M5 3 2.8 5.2M5 3l2.2 2.2M11 3v10M11 13l-2.2-2.2M11 13l2.2-2.2"/></svg>'}
function artistAlbumToolbar(){return '<div class="artist-album-sortbar"><button class="btn '+(sort==='chrono'?'on':'')+'" onclick="setArtistAlbumSort(\'chrono\')">Chronologique'+sortGlyph()+'</button><button class="btn '+(sort==='alpha'?'on':'')+'" onclick="setArtistAlbumSort(\'alpha\')">Alphabétique'+sortGlyph()+'</button></div>'}
async function setArtistAlbumSort(mode){if(mode===sort)return;sort=mode;localStorage.setItem('albumSort',sort);const id=artistId,gen=++albumRenderGeneration;content.innerHTML=artistAlbumToolbar()+'<div class="cs fp-library-wait"><span class="spin"></span>Reclassement des albums…</div>';let rows=await(await fetch('/api/albums?artist_id='+encodeURIComponent(id)+'&sort='+encodeURIComponent(sort)+filterQuery(),{cache:'no-store'})).json();if(gen!==albumRenderGeneration||view!=='albums'||artistId!==id)return;albumRows=rows.filter(x=>!/\s*all\s+albums?\s*/i.test((x.title||'').replace(/[()\[\]_-]+/g,' ').trim()));renderArtistAlbums(true,gen)}
// 0.904 -- L'absence d'historique ne signifie pas « jamais écouté ».
// Compteur existant : une écoute enregistrée ne garantit pas l'écoute intégrale.
let virtListenHistory=null;
let virtHistoryFetchedAt=0;
let virtHistoryLoading=false;
let virtHistoryPlayingId='';
let virtLastAlbumPaintKey='';
let virtLastAlbumFirstCard=null;
const virtNorm=s=>String(s||'').normalize('NFKD').replace(/[\u0300-\u036f]/g,'').toLocaleLowerCase().replace(/\s+/g,' ').trim();
function virtAlbumHistoryKey(album,artist){return virtNorm(album)+'\u001f'+virtNorm(artist)}
async function virtLoadAlbumHistory(force=false){
 if(virtHistoryLoading||(!force&&Date.now()-virtHistoryFetchedAt<30000))return;
 virtHistoryLoading=true;
 try{
  const r=await fetch('/api/listening-stats',{cache:'no-store'});
  if(!r.ok)throw Error('Historique indisponible');
  const d=await r.json(),m=new Set();
  for(const t of (d.tracks||[])){
   if(Number(t.play_count)>0&&t.album){
    m.add(virtAlbumHistoryKey(t.album,t.albumartist||t.artist));
    // Certains albums n'ont pas de tag ALBUMARTIST; garder l'artiste de piste en repli.
    if(t.artist)m.add(virtAlbumHistoryKey(t.album,t.artist));
   }
  }
  virtListenHistory=m;virtHistoryFetchedAt=Date.now();
 }catch(e){console.warn('État des albums : historique indisponible',e);virtListenHistory=null;virtHistoryFetchedAt=Date.now()}
 finally{virtHistoryLoading=false;virtLastAlbumPaintKey='';virtPaintAlbumStates(lastState)}
}
function virtPaintAlbumStates(state){
 if(view!=='allalbums'&&view!=='albums')return;
 const cards=[...document.querySelectorAll('#content .album-card[data-album-id]')];
 if(!cards.length)return;
 const paintKey=[view, state&&state.active, state&&state.transport, state&&state.album_id, state&&state.album, state&&state.artist, virtHistoryFetchedAt].join('|');
 if(virtLastAlbumPaintKey===paintKey&&virtLastAlbumFirstCard===cards[0])return;
 virtLastAlbumPaintKey=paintKey;virtLastAlbumFirstCard=cards[0];
 const byId=new Map(virtVisibleAlbumRows().map((x,i)=>[String(x.id),{row:x,index:i}]));
 const playing=!!(state&&state.active&&state.transport!=='STOPPED');
 const currentId=playing?String(state.album_id||''):'';
 const currentKey=playing?virtAlbumHistoryKey(state.album,state.albumartist||state.artist):'';
 for(const card of cards){
  const id=card.dataset.albumId;
  const entry=byId.get(id),row=entry&&entry.row;
  if(!row)continue;
  const key=virtAlbumHistoryKey(row.title,row.artist_name||row.artist||artistName);
  const matchedId=!!(currentId&&byId.has(currentId));
  const isPlaying=playing&&(matchedId?currentId===id:!!(currentKey&&key===currentKey));
  const heard=!!(virtListenHistory&&virtListenHistory.has(key));
  card.classList.remove('virt-album-untracked','virt-album-played','virt-album-playing');
  card.classList.add(isPlaying?'virt-album-playing':heard?'virt-album-played':'virt-album-untracked');
  const label=isPlaying?'En cours de lecture':virtListenHistory===null?'Historique indisponible':heard?'Écoute enregistrée':'Aucun historique d’écoute enregistré';
  card.setAttribute('title',label);card.setAttribute('aria-label',(row.title||'Album')+' — '+label);
 }
 // Move only a DOM tile: data-index and albumRows order remain untouched.
 // A second pass after each render retains the selected sort for all other albums.
 const groups=new Set(cards.map(c=>c.parentElement).filter(g=>g&&g.classList.contains('grid')));
 for(const g of groups){
  const ordered=[...g.querySelectorAll(':scope > .album-card[data-album-id]')];
  ordered.sort((a,b)=>{
   const ap=a.classList.contains('virt-album-playing')?0:1,bp=b.classList.contains('virt-album-playing')?0:1;
   return ap-bp||((byId.get(a.dataset.albumId)||{}).index??1e9)-((byId.get(b.dataset.albumId)||{}).index??1e9);
  });
  // Aucune reconstruction des pochettes, seulement un déplacement DOM si nécessaire.
  for(let i=0;i<ordered.length;i++)if(g.children[i]!==ordered[i])g.insertBefore(ordered[i],g.children[i]||null);
 }
}
function virtAlbumAfterRender(){virtPaintAlbumStates(lastState);void virtLoadAlbumHistory()}
function renderArtistAlbums(hydrate=true,gen=albumRenderGeneration){virtSetCoverSize(virtCoverSize());virtSetCoverRatio(Math.round(virtCoverRatio()*100));content.innerHTML=filterToggleHTML()+artistAlbumToolbar()+virtLibraryTools()+virtAllAlbumsResetHTML()+'<div class="grid album-grid">'+virtVisibleAlbumRows().map(x=>`<div class="card album-card" data-album-id="${esc(x.id)}"><img class="thumb" loading="lazy" src="${esc(x.art)}"><div class="ct album-card-title">${x.year&&x.year<9999?esc(x.year)+' — ':''}${esc(x.title)}</div></div>`).join('')+'</div>'+(virtSearchTerm&&!virtVisibleAlbumRows().length?'<div class="cs virt-search-empty">Aucun album trouvé.</div>':'');if(hydrate)hydrateAlbumYears(gen);virtUpdateStats();virtFilterVisible(virtSearchTerm);requestAnimationFrame(()=>requestAnimationFrame(virtPaintPill));virtAlbumAfterRender()}
async function hydrateAlbumYears(gen=albumRenderGeneration){const current=albumRows,missing=current.filter(x=>!x.year||x.year>=9999);if(!missing.length)return;let changed=false;await Promise.all(missing.map(async x=>{try{let r=await fetch('/api/album-year?id='+encodeURIComponent(x.id),{cache:'no-store'});if(!r.ok)return;let d=await r.json(),y=Number(d.year)||0;if(y>0&&y<9999){x.year=y;x.date=String(y);x.date_key=[y,1,1];changed=true;if(gen===albumRenderGeneration&&view==='albums'){let card=[...document.querySelectorAll('.album-card')].find(el=>el.dataset.albumId===String(x.id)),title=card&&card.querySelector('.album-card-title');if(title)title.textContent=y+' — '+(x.title||'')}}}catch(e){console.warn('Année album:',x.title,e)}}));if(!changed||gen!==albumRenderGeneration||view!=='albums'||albumRows!==current)return;if(sort==='alpha')albumRows.sort((a,b)=>(a.title||'').localeCompare(b.title||'',undefined,{sensitivity:'base'}));else albumRows.sort((a,b)=>((Number(a.year)||9999)-(Number(b.year)||9999))||(a.title||'').localeCompare(b.title||'',undefined,{sensitivity:'base'}));renderArtistAlbums(false,gen)}
async function toggleAlbumSort(){sort=sort==='chrono'?'alpha':'chrono';localStorage.setItem('albumSort',sort);updateAlbumSortButton();const id=artistId,gen=++albumRenderGeneration;let rows=await(await fetch('/api/albums?artist_id='+encodeURIComponent(id)+'&sort='+encodeURIComponent(sort)+filterQuery(),{cache:'no-store'})).json();if(gen!==albumRenderGeneration||view!=='albums'||artistId!==id)return;albumRows=rows.filter(x=>!/\s*all\s+albums?\s*/i.test((x.title||'').replace(/[()\[\]_-]+/g,' ').trim()));renderArtistAlbums(true,gen)}
async function allAlbums(){const presentation=++virtPresentationGeneration;
    view='allalbums';setMainViewClass('allalbums');let src=await fetch('/api/library-source',{cache:'no-store'}).then(r=>r.json()).catch(()=>({name:'FredPlayer'}));if(presentation!==virtPresentationGeneration)return;setHeaderBrand(src.name||'FredPlayer');setHeaderAlbum('');artistId=null;artistName='';albumId=null;bottomnav.style.display='none';crumb.textContent='Albums';navState('albums');
    let waitText=allAlbumMode==='chrono'?'Je dois scanner ta médiathèque pour classer les albums par année… Cela prend un petit peu de temps. Merci pour ta patience.':(allAlbumMode==='genres'?'Je dois lire les tags Genre de ta médiathèque… Cela peut prendre un petit peu de temps lors du premier passage. Merci pour ta patience.':'Chargement de tous les albums…');
    content.innerHTML='<div class="cs fp-library-wait"><span class="spin"></span>'+esc(waitText)+'</div>';
    await refreshFilterState();if(presentation!==virtPresentationGeneration)return;let apiSort=allAlbumMode==='chrono'?'chrono':(allAlbumMode==='genres'?'genres':'alpha');const rows=await(await fetch('/api/all-albums?sort='+encodeURIComponent(apiSort)+filterQuery(),{cache:'no-store'})).json();if(presentation!==virtPresentationGeneration)return;albumRows=rows;
    renderAllAlbums();
}
function allAlbumToolbar(){return filterToggleHTML()+'<div class="album-toolbar"><button class="btn '+(allAlbumMode==='alpha'?'on':'')+'" onclick="setAllAlbumMode(\'alpha\')">Alphabétique'+sortGlyph()+'</button><button class="btn '+(allAlbumMode==='chrono'?'on':'')+'" onclick="setAllAlbumMode(\'chrono\')">Chronologique'+sortGlyph()+'</button><button class="btn '+(allAlbumMode==='genres'?'on':'')+'" onclick="setAllAlbumMode(\'genres\')">Genres'+sortGlyph()+'</button></div>'}
function albumCards(rows,list){if(list){return '<div class="album-list">'+rows.map((a,i)=>'<div class="album-list-row album-card" data-index="'+i+'" data-album-id="'+esc(a.id)+'"><img class="album-list-thumb" loading="lazy" src="'+esc(a.art)+'"><div class="album-list-text"><div class="album-list-title">'+(a.year&&a.year<9999?esc(a.year)+' — ':'')+esc(a.title)+'</div><div class="album-list-artist">'+esc(a.artist_name||a.artist||'')+'</div></div></div>').join('')+'</div>'}return '<div class="grid all-album-grid">'+rows.map((a,i)=>'<div class="card album-card" data-index="'+i+'" data-album-id="'+esc(a.id)+'"><img class="thumb" loading="lazy" src="'+esc(a.art)+'"><div class="ct">'+(a.year&&a.year<9999?esc(a.year)+' — ':'')+esc(a.title)+'</div><div class="cs">'+esc(a.artist_name||a.artist||'')+'</div></div>').join('')+'</div>'}
function renderAllAlbums(){
    const portrait=isPortraitArtistsLayout(),list=albumViewMode==='list';
    document.body.classList.toggle('album-portrait-list',list);document.body.classList.toggle('album-portrait-wall',portrait&&!list);
    const toolbar=allAlbumToolbar()+virtLibraryTools()+virtAllAlbumsResetHTML();virtSetCoverSize(virtCoverSize());virtSetCoverRatio(Math.round(virtCoverRatio()*100));
    if(allAlbumMode==='genres'){
        let groups=new Map();for(const a of virtVisibleAlbumRows()){let gs=Array.isArray(a.genres)&&a.genres.length?a.genres:['(Sans genre)'];for(const g of gs){if(!groups.has(g))groups.set(g,[]);groups.get(g).push(a)}}
        let html=[...groups.entries()].sort((a,b)=>a[0].localeCompare(b[0],undefined,{sensitivity:'base'})).map(([g,rows])=>'<section class="genre-section"><div class="genre-title">'+esc(g)+'</div>'+albumCards(rows,list)+'</section>').join('');content.innerHTML=toolbar+(html||'<div class="cs">'+(virtSearchTerm?'Aucun album trouvé.':'Aucun genre trouvé.')+'</div>');
    }else content.innerHTML=toolbar+albumCards(virtVisibleAlbumRows(),list)+(virtSearchTerm&&!virtVisibleAlbumRows().length?'<div class="cs virt-search-empty">Aucun album trouvé.</div>':'');
    updateArtistViewToggle();updateAlbumViewToggle();virt14PaintMini(lastState);virtUpdateStats();virtFilterVisible(virtSearchTerm);requestAnimationFrame(()=>requestAnimationFrame(virtPaintPill));virtAlbumAfterRender();
}
async function setAllAlbumMode(mode){allAlbumMode=mode;localStorage.setItem('allAlbumMode',mode);let waitText=mode==='chrono'?'Je dois scanner ta médiathèque pour classer les albums par année… Cela prend un petit peu de temps. Merci pour ta patience.':(mode==='genres'?'Je dois lire les tags Genre de ta médiathèque… Cela peut prendre un petit peu de temps lors du premier passage. Merci pour ta patience.':'Chargement de tous les albums…');content.innerHTML=allAlbumToolbar()+'<div class="cs fp-library-wait"><span class="spin"></span>'+esc(waitText)+'</div>';let apiSort=mode==='chrono'?'chrono':(mode==='genres'?'genres':'alpha');albumRows=await(await fetch('/api/all-albums?sort='+encodeURIComponent(apiSort)+filterQuery(),{cache:'no-store'})).json();renderAllAlbums()}
async function toggleAllAlbumSort(){await setAllAlbumMode(allAlbumMode==='chrono'?'alpha':'chrono')}
async function contextualAlbums(){
    // Depuis le panneau Lecture, le contexte est la musique en cours, pas le dernier artiste visité.
    if(view==='album'&&lastState&&lastState.active&&playingArtistId){await albums(playingArtistId,playingArtistName||lastState.artist||'');return}
    if(view==='album'&&artistId){await albums(artistId,artistName);return}
    if(view==='albums'){await allAlbums();return}
    if(view==='allalbums'){return}
    await allAlbums();
}


/* 0.965-2: phone portrait listening layout; all audio endpoints stay unchanged. */
let virt9651Central='cover',virt9651DiscoRows=[],virt9651DiscoArtist='';
let virt9659DiscoSort='chrono',virt9659DiscoOpenedTop=false;
function virt9651ShowHeader(yes){
 const b=document.getElementById('virtDiscographyButton');
 if(!b)return;
 b.classList.toggle('virt9651-head-discography',!!yes&&virtIsPhonePortraitAlbum());
 b.onclick=(view==='album-preview'||(!!yes&&virtIsPhonePortraitAlbum()))?virt9651HeaderDiscography:()=>virtToggleDiscography();
 b.setAttribute('aria-label','Discographie');
}
function virt9651HeaderDiscography(){
 if(view==='album-preview'){virtPortraitDiscography();return}
 if(view==='album'&&document.body.classList.contains('virt9651-phone')){void virt9651ShowDiscography();return}
 if(view==='album')void virtToggleDiscography();
}
function virt9651ApplyPlayer(){
 const portrait=virtIsPhonePortraitAlbum();
 virt9651ShowHeader(portrait);
 if(!portrait)return;
 document.body.classList.add('virt9651-phone');virt9651Central='cover';
 const host=document.createElement('section');host.className='virt9651-player';
 host.innerHTML='<div class="virt9651-ident"><button type="button" id="virt9651Artist" class="virt9651-artist" onclick="void virt9651ShowDiscography()" aria-label="Afficher la discographie de cet artiste" aria-pressed="false" title="Discographie de cet artiste"></button><div id="virt9651Album" class="virt9651-album"></div></div>'+
 '<div id="virt9651Central" class="virt9651-central"></div><div id="virt9651Volume" class="virt9651-volume"></div><div id="virt9651Track" class="virt9651-track virt15-live-title" aria-label="Piste en cours"></div><div id="virt9651Tech" class="virt9651-tech" aria-label="Informations techniques de la piste"></div>';
 content.prepend(host);
 const legacyPortraitTabs=content.querySelector('.mobile-player-topnav');
 if(legacyPortraitTabs)legacyPortraitTabs.remove();
 // Single row, four controls. Album preview is navigation only, no playback side effects.
 const central=document.getElementById('virt9651Central');
 for(const id of ['playerVisualShell','virtDiscographyWall','sidepanel']){
  const node=document.getElementById(id);if(node)central.appendChild(node);
 }
 const volume=document.getElementById('mpf3-volume');
 if(volume)document.getElementById('virt9651Volume').appendChild(volume);
 const wall=document.getElementById('virtDiscographyWall');if(wall)wall.hidden=true;
 const side=document.getElementById('sidepanel');if(side)side.hidden=true;
 const shell=document.getElementById('playerVisualShell');if(shell){shell.hidden=false;shell.style.removeProperty('display')}
 virt9651Switch('cover');virt9651Refresh(lastState||{});
}
function virt9652ReturnAlbum(){void virtOpenPlayingAlbum()}
function virt9651Switch(mode){
 if(!document.body.classList.contains('virt9651-phone'))return;
 if(mode===virt9651Central&&(mode==='lyrics'||mode==='vu'))mode='cover';
 const previous=virt9651Central;virt9651Central=mode;
 document.body.classList.toggle('virt9659-discography-active',mode==='disco');
 const panel=document.getElementById('virt9651Central');
 if(panel&&previous!==mode){
  panel.classList.remove('virt9652-slide-left','virt9652-slide-right');void panel.offsetWidth;
  panel.classList.add(mode==='cover'?'virt9652-slide-right':'virt9652-slide-left');
 }
 const shell=document.getElementById('playerVisualShell'),wall=document.getElementById('virtDiscographyWall'),side=document.getElementById('sidepanel');
 if(shell)shell.hidden=mode==='lyrics'||mode==='disco'||mode==='quality';
 if(wall)wall.hidden=mode!=='disco';
 if(side)side.hidden=mode!=='lyrics';
 if(mode==='lyrics'){sideMode='lyrics';renderSide()}
 else if(mode==='vu'||mode==='cover'){
  if(sideMode==='lyrics')sideMode='playlist';
  playerVisualMode=mode==='vu'?'vu':'cover';applyPlayerVisualMode();
 }
 virt14SyncContext(lastState);
 if(previous==='disco'&&mode!=='disco'){
  const sortCapsule=document.getElementById('virt9659DiscoSort');if(sortCapsule)sortCapsule.hidden=true;
  if(virt9659DiscoOpenedTop)virtDiscographySetTop(false);
  virt9659DiscoOpenedTop=false;
  virtContextReset();
 }
 const btn=document.getElementById('virtDiscographyButton');if(btn)btn.setAttribute('aria-pressed',String(mode==='disco'));
 const artistButton=document.getElementById('virt9651Artist');
 if(artistButton){artistButton.setAttribute('aria-pressed',String(mode==='disco'));artistButton.setAttribute('aria-label',mode==='disco'?'Fermer la discographie de cet artiste':'Afficher la discographie de cet artiste');}
}
function virt9659RenderDiscography(){
 const wall=document.getElementById('virtDiscographyWall');if(!wall)return;
 const rows=virt9659DiscoSort==='alpha'
  ?[...virt9651DiscoRows].sort((a,b)=>String(a.title||'').localeCompare(String(b.title||''),'fr',{sensitivity:'base',numeric:true}))
  :virt9651DiscoRows;
 wall.innerHTML='<div class="virt9651-discotitle">'+esc(virt9651DiscoArtist)+'</div><div class="virt9651-discogrid">'+rows.map(a=>'<button type="button" class="virt9651-discocard" data-album-id="'+esc(a.id)+'"><img src="'+esc(a.art||'')+'" loading="lazy"><span>'+esc(a.title||'Album')+'</span></button>').join('')+'</div>';
}
function virt9659ChooseDiscoSort(mode){
 if(virt9651Central!=='disco'||(mode!=='chrono'&&mode!=='alpha'))return;
 virt9659DiscoSort=mode;
 for(const name of ['chrono','alpha']){
  const btn=document.getElementById('virt9659Disco'+(name==='chrono'?'Chrono':'Alpha'));
  if(btn){btn.classList.toggle('on',name===mode);btn.setAttribute('aria-pressed',String(name===mode));}
 }
 virt9659RenderDiscography();
}
async function virt9651ShowDiscography(){
 if(virt9651Central==='disco'){virt9651Switch('cover');return}
 const artistNameNow=(lastState&&lastState.active&&lastState.artist)||albumInfo?.artist||'',gen=virtPresentationGeneration,request=++virtDiscographyRequest;
 const wall=document.getElementById('virtDiscographyWall');if(!wall)return;
 const row=document.getElementById('virtUnifiedExtraRow');
 virt9659DiscoOpenedTop=!!(row&&row.hidden);
 if(virt9659DiscoOpenedTop)virtDiscographySetTop(true);
 let sortCapsule=document.getElementById('virt9659DiscoSort');
 if(!sortCapsule&&row){
  sortCapsule=document.createElement('div');sortCapsule.id='virt9659DiscoSort';sortCapsule.className='virt9659-discosort';
  sortCapsule.innerHTML='<button type="button" id="virt9659DiscoCover" onclick="virt9651Switch(\'cover\')">Pochette</button><button type="button" id="virt9659DiscoChrono" onclick="virt9659ChooseDiscoSort(\'chrono\')" aria-pressed="true" class="on">Chrono</button><button type="button" id="virt9659DiscoAlpha" onclick="virt9659ChooseDiscoSort(\'alpha\')" aria-pressed="false">Alpha</button>';
  row.prepend(sortCapsule);
 }
 virt9659DiscoSort='chrono';
 if(sortCapsule)sortCapsule.hidden=false;
 virt9651Switch('disco');
 for(const name of ['chrono','alpha']){
  const btn=document.getElementById('virt9659Disco'+(name==='chrono'?'Chrono':'Alpha'));
  if(btn){btn.classList.toggle('on',name==='chrono');btn.setAttribute('aria-pressed',String(name==='chrono'));}
 }
 wall.innerHTML='<p class="cs">Chargement de la discographie…</p>';
 try{
  const key=await virt15DiscographyArtist(artistNameNow);
  if(request!==virtDiscographyRequest||gen!==virtPresentationGeneration||view!=='album'||virt9651Central!=='disco')return;
  if(!key)throw Error('Artiste introuvable');
  const r=await fetch('/api/albums?artist_id='+encodeURIComponent(key)+'&sort=chrono&filters=0',{cache:'no-store'});
  const rows=await r.json();if(!r.ok||!Array.isArray(rows))throw Error('Discographie indisponible');
  if(request!==virtDiscographyRequest||gen!==virtPresentationGeneration||view!=='album'||virt9651Central!=='disco')return;
  virt9651DiscoRows=rows;virt9651DiscoArtist=artistNameNow;
  virt9659RenderDiscography();
  wall.onclick=ev=>{const b=ev.target.closest('[data-album-id]');if(b){const album=rows.find(a=>String(a.id)===String(b.dataset.albumId));if(album){artistId=key;artistName=artistNameNow;albumRows=rows;void virtOpenPortraitAlbum(album.id)}}};
 }catch(e){if(request===virtDiscographyRequest&&gen===virtPresentationGeneration&&view==='album'&&virt9651Central==='disco')wall.innerHTML='<p class="cs">'+esc(String(e.message||e))+'</p>'}
}
function virt9651Refresh(s){
 if(!document.body.classList.contains('virt9651-phone'))return;
 const put=(id,value)=>{const e=document.getElementById(id);if(e)e.textContent=value||''};
 put('virt9651Artist',(s&&s.active&&s.artist)||albumInfo?.artist||'');
 put('virt9651Album',(s&&s.active&&s.album)||albumInfo?.album||'');
 put('virt9651Track',virt15PlayingTitle(s));
 put('virt9651Tech',virt14TrackTechText(s));
 const vol=document.getElementById('virt9651Volume');if(vol)vol.hidden=!!(s&&s.audio_engine==='virtuoso')||(mpf3VolumeLast&&mpf3VolumeLast.available===false);
}

/* 0.965-14 — consultation in both orientations. VIEW is used only to obtain
   the existing album metadata/technical fields and to support explicit selection.
   STATE and the renderer queue are never activated by opening the view. */
let virtPortraitAlbumMode='normal',virtPortraitAlbumData=null;
let virtPresentationGeneration=0,virtViewTail=Promise.resolve(),virtPlayingAlbum=null;
function virtIsPhonePortraitAlbum(){return window.matchMedia('(max-width:700px) and (orientation:portrait)').matches&&!document.body.classList.contains('force-landscape')}
function virt14ViewOperation(gen,operation){
 const next=virtViewTail.catch(()=>{}).then(async()=>gen===virtPresentationGeneration?operation():null);
 virtViewTail=next.catch(()=>{});
 return next;
}
async function virt14ReadLoadedAlbum(path,body,gen){
 return virt14ViewOperation(gen,async()=>{
  const r=await fetch(path,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body||{})});
  if(!r.ok||gen!==virtPresentationGeneration)return null;
  const response=await fetch('/api/album',{cache:'no-store'});
  return response.ok&&gen===virtPresentationGeneration?response.json():null;
 });
}
function virt14SameTitle(a,b){return !!String(a||'').trim()&&String(a).trim()===String(b||'').trim()}
function virt14Index(value,count){
 return Number.isInteger(value)&&value>=0&&value<count?value:-1;
}
function virt14FindTrack(track,tracks){
 if(!track||!Array.isArray(tracks))return -1;
 const title=tracks.map((t,i)=>({t,i})).filter(({t})=>virt14SameTitle(t.title,track.title));
 const match=title.filter(({t})=>Number(t.disc)>0&&Number(t.track)>0&&Number(t.disc)===Number(track.disc)&&Number(t.track)===Number(track.track));
 if(match.length===1){
  const a=Number(track.duration),b=Number(match[0].t.duration);
  return a>0&&b>0&&Math.abs(a-b)>2?-1:match[0].i;
 }
 if(match.length>1)return -1;
 // Disc inference/normalisation may legitimately differ between the two APIs.
 // Only a unique title, with compatible known duration, may bridge that difference.
 if(title.length!==1)return -1;
 const a=Number(track.duration),b=Number(title[0].t.duration);
 return a>0&&b>0&&Math.abs(a-b)>2?-1:title[0].i;
}
async function virtOpenPortraitAlbum(id,opts={}){
 const gen=++virtPresentationGeneration;
 const row=albumRows.find(a=>String(a.id)===String(id))||{};
 const portrait=virtIsPhonePortraitAlbum();
 view='album-preview';albumId=id;virtPortraitAlbumData=null;bottomnav.style.display='';navState('albums');
 setMainViewClass('artist-albums');document.body.classList.toggle('virt9651-preview',portrait);virt9651ShowHeader(true);setHeaderBrand(artistName||row.artist||'Virtuoso');setHeaderAlbum('');crumb.textContent='';
 content.innerHTML='<div class="cs">Chargement des pistes…</div>';
 try{
  // Preserve the portrait consultation order (the normal loaded order is used
  // in landscape); retrieve existing technical data and saved mode via VIEW.
  let raw=null;
  if(portrait){
   const response=await fetch('/api/discography-tracks?id='+encodeURIComponent(id),{cache:'no-store'});
   if(!response.ok)throw Error('Album indisponible');
   raw=await response.json();
  }
  if(gen!==virtPresentationGeneration||view!=='album-preview')return;
  const loaded=await virt14ReadLoadedAlbum('/api/load-album',{id},gen);
  if(gen!==virtPresentationGeneration||view!=='album-preview')return;
  if(!loaded||String(loaded.album_id)!==String(id))throw Error('Album indisponible');
  const tracks=raw?raw.tracks:loaded.tracks;
  if(!Array.isArray(tracks))throw Error('Pistes indisponibles');
  virtPortraitAlbumData={id:String(id),title:loaded.album||raw?.title||row.title||'',artist:loaded.artist||raw?.artist||row.artist||'',art:loaded.art||row.art||'',tracks,loaded};
  virtPortraitAlbumMode=loaded.mode||'normal';
  virt14RenderConsultation();
  virt14PaintConsultation(lastState,!!opts.scroll);
 }catch(e){if(gen===virtPresentationGeneration&&view==='album-preview')content.innerHTML='<div class="cs">Impossible de consulter cet album.</div>'}
}
function virt14RenderConsultation(){
 const d=virtPortraitAlbumData;if(!d)return;
 d.techText=virt14AlbumTechText(d);
 let list='',lastDisc=null;
 d.tracks.forEach((t,i)=>{
  if(t.disc!==lastDisc){lastDisc=t.disc;if(lastDisc!=null&&d.tracks.some(z=>z.disc!==lastDisc))list+='<div class="virt965-disc">Disque '+esc(String(lastDisc))+'</div>'}
  const time=Number(t.duration)>0?fmt(t.duration):'—';
  list+='<div class="virt965-track" data-virt14-preview="'+i+'" onclick="virtStartPortraitAlbum('+i+')"><span class="virt965-num">'+esc(String(t.track??''))+'</span><span class="virt14-row-icon" aria-hidden="true"><svg viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M3 9h4l5-4v14l-5-4H3zM16 9c2 2 2 4 0 6M19 6c4 4 4 8 0 12"/></svg></span><button type="button" class="virt965-tracktitle" onclick="event.stopPropagation();virtStartPortraitAlbum('+i+')" title="'+esc(t.title||'Piste')+'">'+esc(t.title||'Piste')+'</button><span class="virt14-row-time"><span class="virt965-duration">'+time+'</span><button type="button" class="btn virt14-see" hidden onclick="event.stopPropagation();returnToNowPlaying()">Voir</button></span><button type="button" class="virt14-add" onclick="virt14AddConsulted('+i+',event)" aria-label="Ajouter à la playlist">＋</button></div>';
 });
 content.innerHTML='<section class="virt965-album"><div class="virt965-summary"><div class="virt965-albumdetails"><div><div class="virt965-label">ARTISTE</div><div class="virt965-artist">'+esc(d.artist)+'</div><div class="virt965-label">ALBUM</div><div class="virt965-title">'+esc(d.title)+'</div></div>'+
 '<div class="virt965-actions" id="virt14AlbumActions"><span id="virt14RenduSlot"></span><button type="button" id="virt965Gapless" class="btn" onclick="virtTogglePortraitGapless()">Gapless</button><span id="virt14CastSlot"></span></div></div>'+
 '<img class="virt965-cover" '+(d.art?'src="'+esc(d.art)+'"':'')+' alt="Pochette de '+esc(d.title)+'"></div>'+
 '<div class="virt965-trackhead"><strong>Pistes</strong><button type="button" class="btn virt14-in-progress" id="virt14InProgress" hidden onclick="returnToNowPlaying()">En cours</button><button type="button" class="btn virt965-playalbum" onclick="virtStartPortraitAlbum(0,true)">▶ Lire l’album</button></div>'+
 '<div class="virt965-tracks">'+list+'</div></section>';
 setHeaderBrand(d.artist||'Virtuoso');setHeaderAlbum(d.title);
 virtPaintPortraitGapless();virt14PlaceContextControls();virt14SyncContext(lastState);
 void virtReadAudioEngine().catch(()=>{});
}
function virtPaintPortraitGapless(){const b=document.getElementById('virt965Gapless');if(b){b.classList.toggle('on',virtPortraitAlbumMode==='gapless');b.setAttribute('aria-pressed',String(virtPortraitAlbumMode==='gapless'))}}
function virtTogglePortraitGapless(){
 if(view!=='album-preview'||!virtPortraitAlbumData)return;
 // Local preference for the consulted album, applied only on explicit playback.
 virtPortraitAlbumMode=virtPortraitAlbumMode==='gapless'?'normal':'gapless';virtPaintPortraitGapless();
}
function virtPortraitDiscography(){
 const name=virtPortraitAlbumData?.artist;
 if(name&&artistId&&virt14SameTitle(name,artistName)){void albums(artistId,artistName);return}
 if(name&&playingArtistId&&virt14SameTitle(name,playingArtistName)){void albums(playingArtistId,playingArtistName);return}
 const rows=artistRows.filter(a=>virt14SameTitle(a.title,name));
 if(rows.length===1){void albums(rows[0].id,rows[0].title);return}
 void allAlbums();
}
let virt14ExplicitBusy=false;
async function virt14Selection(i,wholeAlbum=false){
 if(!virtPortraitAlbumData||view!=='album-preview')return null;
 const gen=virtPresentationGeneration,d=virtPortraitAlbumData;
 const current=await virt14ReadLoadedAlbum('/api/load-album',{id:d.id},gen);
 if(!current||gen!==virtPresentationGeneration||view!=='album-preview'||String(current.album_id)!==d.id)return null;
 const index=wholeAlbum?0:virt14FindTrack(d.tracks[i],current.tracks);
 if(index<0||index>=current.tracks.length){toastMsg('Piste non identifiée avec certitude');return null}
 return {current,index,gen};
}
async function virtStartPortraitAlbum(i,wholeAlbum=false){
 if(virt14ExplicitBusy)return;
 virt14ExplicitBusy=true;
 try{
  const result=await virt14Selection(i,wholeAlbum);if(!result)return;
  const {current,index,gen}=result;
  albumInfo=current;
  if(virtPortraitAlbumMode!==(albumInfo.mode||'normal')){
    const m=await fetch('/api/mode',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({mode:virtPortraitAlbumMode})});
    if(!m.ok){toastMsg('Mode de lecture indisponible');return}
    albumInfo.mode=virtPortraitAlbumMode;
  }
  if(gen!==virtPresentationGeneration)return;
  virtPlayingAlbum=albumInfo;
  view='album';bottomnav.style.display='none';sideMode='playlist';renderAlbum();
  await start(index);await update();
 }catch(e){toastMsg('Chargement de l’album impossible')}
 finally{virt14ExplicitBusy=false}
}
async function virt14AddConsulted(i,ev){
 if(ev)ev.stopPropagation();
 if(virt14ExplicitBusy)return;
 virt14ExplicitBusy=true;
 try{const result=await virt14Selection(i);if(result&&result.gen===virtPresentationGeneration)await addTrackToPlaylist(result.index,ev)}
 catch(e){toastMsg('Ajout impossible')}
 finally{virt14ExplicitBusy=false}
}
async function openAlbum(id){await virtOpenPortraitAlbum(id)}

function fmtDiscTotal(s){s=Math.max(0,Math.floor(Number(s)||0));const h=Math.floor(s/3600),m=Math.floor((s%3600)/60),sec=s%60;return h?`${h}:${String(m).padStart(2,'0')}:${String(sec).padStart(2,'0')}`:`${m}:${String(sec).padStart(2,'0')}`}
function discTotal(disc){return (albumInfo.tracks||[]).reduce((sum,t)=>sum+(Number(t.disc)===Number(disc)?(Number(t.duration)||0):0),0)}
function renderTracks(){let h='',lastDisc=null;albumInfo.tracks.forEach((t,i)=>{if(t.disc!==lastDisc){lastDisc=t.disc;h+=`<div class="disc"><span>CD ${t.disc}</span><span class="disc-total">${fmtDiscTotal(discTotal(t.disc))}</span></div>`}h+=`<div id="tr${i}" class="track fp-track" data-track-index="${i}"><div class="fp-eq" aria-hidden="true"><span></span><span></span><span></span></div><div class="num">${t.track||i+1}</div><div class="fp-track-title">${esc(t.title)}</div><div class="dur">${fmt(t.duration)}</div><button class="track-add" type="button" data-add-track="${i}" title="Ajouter à la Playlist" aria-label="Ajouter ${esc(t.title)} à la Playlist">＋</button></div>`});return h}

function updateTrackVisualState(s){
    if(!albumInfo)return;
    const same=virt14VerifiedPlaying(s,albumInfo);
    const current=same?virt14Index(s.index,(albumInfo.tracks||[]).length):-1;
    const paused=same&&current>=0&&s.transport==='PAUSED_PLAYBACK';
    document.querySelectorAll('.fp-track[data-track-index]').forEach(row=>{
        const i=Number(row.dataset.trackIndex);
        row.classList.toggle('fp-current',same&&i===current);
        row.classList.toggle('fp-past',same&&i<current);
        row.classList.toggle('fp-paused',paused&&i===current);
    });
}

async function updateLyricsAvailability(force=false){
    if(!albumInfo)return;
    let s=lastState;
    let idx=0,scope='view';
    if(s&&s.active&&s.album_id===albumInfo.album_id){idx=Number(s.index)||0;scope='playing'}
    else if(s&&s.selected_index!=null&&s.album_id===albumInfo.album_id){idx=Number(s.selected_index)||0;scope='playing'}

    let key=albumInfo.album_id+'|'+scope+'|'+idx;
    if(!force&&key===lyricsAvailabilityKey)return;
    lyricsAvailabilityKey=key;
    lyricsAvailable=false;
    virt14SyncContext(lastState);
    const requestId=++lyricsAvailabilitySequence;
    const requestedAlbum=albumInfo.album_id;

    let b=document.getElementById('tabLyrics'),mb=document.getElementById('mobileTabLyrics');
    if(b){b.disabled=true;b.title='Vérification des paroles…'}
    if(mb){mb.disabled=true;mb.title='Vérification des paroles…'}
    try{
        let r=await fetch('/api/lyrics?scope='+encodeURIComponent(scope)+'&index='+encodeURIComponent(idx),{cache:'no-store'});
        let d=await r.json();
        if(requestId!==lyricsAvailabilitySequence||!albumInfo||albumInfo.album_id!==requestedAlbum)return;
        if(!r.ok||d.status==='error')throw Error(d.error||'Paroles momentanément indisponibles');
        lyricsAvailable=!!(d&&d.lyrics);
    }catch(e){
        if(requestId!==lyricsAvailabilitySequence||!albumInfo||albumInfo.album_id!==requestedAlbum)return;
        lyricsAvailabilityKey=''; // retry later: temporary failure is not missing lyrics
        lyricsAvailable=false;
    }
    b=document.getElementById('tabLyrics');mb=document.getElementById('mobileTabLyrics');
    if(b){
        b.disabled=!lyricsAvailable;
        b.title=lyricsAvailable?'Paroles disponibles':'Aucune parole disponible';
    }
    if(mb){
        mb.disabled=!lyricsAvailable;
        mb.title=lyricsAvailable?'Paroles disponibles':'Aucune parole disponible';
    }
    if(!lyricsAvailable&&sideMode==='lyrics'){
        sideMode='playlist';
        renderSide();
    }
    virtSyncUnifiedLyrics();
}
function renderSide(){
    virtSyncUnifiedLyrics();
    let p=document.getElementById('sidepanel');if(!p)return;
    let _pl=document.getElementById('tabPlaylist');if(_pl)_pl.classList.toggle('on',sideMode==='playlist');
    let _ly=document.getElementById('tabLyrics');if(_ly)_ly.classList.toggle('on',sideMode==='lyrics');
    if(sideMode==='playlist'){if(virtDiscographyActive&&virtDiscographyChosen){const a=virtDiscographyRows.find(x=>String(x.id)===String(virtDiscographyChosen));if(a){void virtDiscographySelect(a);return}}p.innerHTML=renderTracks();return}
    let _lt=(lastState&&lastState.active&&albumInfo&&lastState.album_id===albumInfo.album_id&&lastState.title)?lastState.title:((albumInfo&&albumInfo.tracks&&albumInfo.tracks[0])?albumInfo.tracks[0].title:'');p.innerHTML='<div class="lyrics">'+(_lt?'<div class="lyrics-track-title">'+esc(_lt)+'</div>':'')+'<div class="lyrics-loading">Lecture des paroles…</div></div>';
    loadLyrics()
}
async function loadLyrics(force=false){
    if(sideMode!=='lyrics'||!albumInfo)return;
    let s=lastState;
    let idx=0,scope='view';
    if(s&&s.active&&s.album_id===albumInfo.album_id){idx=Number(s.index)||0;scope='playing'}
    else if(s&&s.selected_index!=null&&s.album_id===albumInfo.album_id){idx=Number(s.selected_index)||0;scope='playing'}

    if(!force&&lyricsIndex===idx&&lyricsAlbumId===albumInfo.album_id)return;
    lyricsIndex=idx;lyricsAlbumId=albumInfo.album_id;
    const requestId=++lyricsDisplaySequence;
    const requestedAlbum=albumInfo.album_id;
    let trackTitle=(s&&s.active&&s.album_id===albumInfo.album_id&&s.title)?s.title:((albumInfo.tracks&&albumInfo.tracks[idx])?albumInfo.tracks[idx].title:'');

    let p=document.getElementById('sidepanel');if(!p)return;
    p.innerHTML='<div class="lyrics">'+(trackTitle?'<div class="lyrics-track-title">'+esc(trackTitle)+'</div>':'')+'<div class="lyrics-loading">Lecture des paroles…</div></div>';
    try{
        let r=await fetch('/api/lyrics?scope='+encodeURIComponent(scope)+'&index='+encodeURIComponent(idx),{cache:'no-store'});
        let d=await r.json();
        if(sideMode!=='lyrics'||requestId!==lyricsDisplaySequence||!albumInfo||albumInfo.album_id!==requestedAlbum)return;
        if(!r.ok||d.status==='error')throw Error(d.error||'Erreur paroles');
        if(d.lyrics){
            p.innerHTML='<div class="lyrics">'+(trackTitle?'<div class="lyrics-track-title">'+esc(trackTitle)+'</div>':'')+(d.tag?'<div class="lyrics-source">'+esc(d.tag)+'</div>':'')+'<div class="lyrics-text">'+esc(d.lyrics)+'</div></div>';
        }else{
            p.innerHTML='<div class="lyrics">'+(trackTitle?'<div class="lyrics-track-title">'+esc(trackTitle)+'</div>':'')+'<div class="lyrics-empty">Pas de paroles dans les métadonnées de ce morceau.</div></div>';
        }
    }catch(e){
        if(sideMode==='lyrics')p.innerHTML='<div class="lyrics">'+(trackTitle?'<div class="lyrics-track-title">'+esc(trackTitle)+'</div>':'')+'<div class="lyrics-empty">Impossible de lire les paroles.</div></div>';
    }
}
function setupPlayerPanelScroll(){
    const p=document.getElementById('sidepanel');
    if(!p)return;
    document.body.classList.remove('player-scroll-compact');

    let lastScroll=p.scrollTop||0;
    const setCompact=(down)=>{
        if(down)document.body.classList.add('player-scroll-compact');
        else document.body.classList.remove('player-scroll-compact');
    };

    /* Molette / pavé tactile : on utilise directement le sens du geste.
       Cela évite de dépendre du moment exact où Chrome émet l'événement scroll. */
    p.addEventListener('wheel',ev=>{
        if(Math.abs(ev.deltaY)<1)return;
        setCompact(ev.deltaY>0);
    },{passive:true});

    /* Scroll natif (molette, barre, tactile) : filet de sécurité. */
    p.addEventListener('scroll',()=>{
        const y=p.scrollTop||0;
        const delta=y-lastScroll;
        if(y<=2)setCompact(false);
        else if(delta>1)setCompact(true);
        else if(delta<-1)setCompact(false);
        lastScroll=y;
    },{passive:true});

    /* Souris : cliquer, maintenir et glisser. On emploie volontairement
       mousedown/mousemove plutôt que Pointer Events : c'est plus robuste
       avec Chrome sous Linux et avec les lignes cliquables de la playlist. */
    let dragging=false,startY=0,startScroll=0,moved=false;
    const onMove=ev=>{
        if(!dragging)return;
        const dy=ev.clientY-startY;
        if(!moved&&Math.abs(dy)<4)return;
        moved=true;
        p.classList.add('fp-dragging');
        p.scrollTop=startScroll-dy;
        setCompact(dy<0);        // main vers le haut = contenu vers le bas
        ev.preventDefault();
    };
    const onUp=()=>{
        if(!dragging)return;
        dragging=false;
        p.classList.remove('fp-dragging');
        document.removeEventListener('mousemove',onMove,true);
        document.removeEventListener('mouseup',onUp,true);
    };
    p.addEventListener('mousedown',ev=>{
        if(ev.button!==0)return;
        dragging=true;moved=false;startY=ev.clientY;startScroll=p.scrollTop;
        document.addEventListener('mousemove',onMove,true);
        document.addEventListener('mouseup',onUp,true);
        ev.preventDefault();
    });
    p.addEventListener('click',ev=>{
        if(!moved)return;
        ev.preventDefault();ev.stopPropagation();
        moved=false;
    },true);

    /* Tactile : le navigateur effectue le scroll, on ne fait que détecter
       le sens pour replier/réafficher le bandeau. */
    let touchY=null;
    p.addEventListener('touchstart',ev=>{
        if(ev.touches&&ev.touches.length)touchY=ev.touches[0].clientY;
    },{passive:true});
    p.addEventListener('touchmove',ev=>{
        if(touchY==null||!ev.touches||!ev.touches.length)return;
        const y=ev.touches[0].clientY,dy=y-touchY;
        if(Math.abs(dy)>3){setCompact(dy<0);touchY=y}
    },{passive:true});
    p.addEventListener('touchend',()=>{touchY=null},{passive:true});
}

function playerVisualStorageKey(){return 'mpf3_player_visual_'+String((albumInfo&&albumInfo.album_id)||'default')}
function loadPlayerVisualMode(){try{let v=localStorage.getItem(playerVisualStorageKey());playerVisualMode=(v==='vu'?'vu':'cover')}catch(e){playerVisualMode='cover'}}
function loadVuPower(){vuPowerOn=true;try{let c=localStorage.getItem('mpf3_vu_cover_color');vuColorFromCover=(c!=='off')}catch(e){vuColorFromCover=true}}
function applyVuPower(){let view=document.getElementById('vuView'),btn=document.getElementById('vuPower');if(view)view.classList.toggle('vu-off',!vuPowerOn);if(btn){btn.classList.toggle('on',vuPowerOn);btn.innerHTML=fpIcon(vuPowerOn?'meterOff':'meter');btn.title=vuPowerOn?'Désactiver les VU-mètres':'Réactiver les VU-mètres';btn.setAttribute('aria-label',btn.title)};if(!vuPowerOn){resetVuGhost();vuNeedleNowL=vuNeedleNowR=-57;let l=document.getElementById('vuNeedleL'),r=document.getElementById('vuNeedleR');if(l)l.style.setProperty('--needle','-57deg');if(r)r.style.setProperty('--needle','-57deg')}}
function toggleVuPower(ev){if(ev){ev.preventDefault();ev.stopPropagation()}vuPowerOn=!vuPowerOn;try{localStorage.setItem('mpf3_vu_power',vuPowerOn?'on':'off')}catch(e){}applyVuPower();if(vuPowerOn){ensureVuEnvelope(lastState||{});startVuAnimation()}}
async function applyVuCoverColor(){let btn=document.getElementById('vuColor');if(btn){btn.classList.toggle('on',vuColorFromCover);btn.title=vuColorFromCover?'Couleurs VU basées sur la pochette : activées':'Couleurs VU basées sur la pochette : désactivées'}let r=document.documentElement;if(!vuColorFromCover||!albumInfo||!albumInfo.art){r.style.setProperty('--vu-cover-tint','transparent');r.style.setProperty('--vu-cover-tint-opacity','0');return}try{let pal=(adaptivePalette&&adaptiveArtKey===albumInfo.art)?adaptivePalette:await dominantPaletteFromArt(albumInfo.art);if(pal&&pal.accent){r.style.setProperty('--vu-cover-tint',pal.accent);r.style.setProperty('--vu-cover-tint-opacity','.58')}else{r.style.setProperty('--vu-cover-tint','transparent');r.style.setProperty('--vu-cover-tint-opacity','0')}}catch(e){}}
function toggleVuColor(ev){if(ev){ev.preventDefault();ev.stopPropagation()}vuColorFromCover=!vuColorFromCover;try{localStorage.setItem('mpf3_vu_cover_color',vuColorFromCover?'on':'off')}catch(e){}applyVuCoverColor();toastMsg(vuColorFromCover?'Couleurs VU : pochette':'Couleurs VU : classiques')}
function trackDetailsRows(mode,s){if(!s||!s.active)return [];const rows=[],add=(name,value)=>{if(value===null||value===undefined||value==='')return;if(typeof value==='number'&&!Number.isFinite(value))return;let v=Array.isArray(value)?value.join(', '):String(value).replaceAll('\u001f',', ');if(v.trim())rows.push([name,v])};if(mode==='technical'){add('Format',s.codec&&s.codec!=='Audio'?s.codec:'');add('Résolution',s.bits>0?s.bits+' bits':'');add('Fréquence',s.sample_rate>0?fmtRate(s.sample_rate):'');add('Débit moyen',s.bitrate>0?s.bitrate+' kb/s':'');add('Durée',s.duration>0?fmt(s.duration):'');add('Taille',s.file_size>0?(s.file_size/(1024*1024)).toLocaleString('fr-FR',{maximumFractionDigits:2})+' Mio':'');add('Source',s.source_type);add('Renderer',s.renderer_name);add('Lectures',s.play_count>0?s.play_count:'');add('Dernière lecture',s.last_played?fmtLastPlayed(s.last_played):'');let tags=s.track_tags||{};for(const [key,label] of [['REPLAYGAIN_TRACK_GAIN','ReplayGain piste'],['REPLAYGAIN_ALBUM_GAIN','ReplayGain album'],['REPLAYGAIN_TRACK_PEAK','ReplayGain pic piste'],['REPLAYGAIN_ALBUM_PEAK','ReplayGain pic album']])add(label,tags[key]);}else{let tags=s.track_tags||{};let labels={TITLE:'Titre',ARTIST:'Artiste',ALBUMARTIST:"Artiste de l’album",'ALBUM ARTIST':"Artiste de l’album",ALBUM:'Album',COMPOSER:'Compositeur',CONDUCTOR:'Chef',ORCHESTRA:'Orchestre',PERFORMER:'Interprète',SOLOIST:'Soliste',LABEL:'Label',PUBLISHER:'Éditeur',DATE:'Date complète',YEAR:'Année',GENRE:'Genre',COMMENT:'Commentaire',TRACKNUMBER:'Piste',DISCNUMBER:'Disque'};for(let [key,val] of Object.entries(tags)){if(/^METADATA_BLOCK_PICTURE$/i.test(key)||/^COVERART/i.test(key))continue;add(labels[key]||key,val)}}return rows}
async function showTrackDetails(mode){let s=lastState||{};try{let r=await fetch('/api/track-details',{cache:'no-store'});if(r.ok)s={...s,...await r.json()}}catch(e){console.warn('Infos piste indisponibles',e)}const title='Informations techniques';const section=(heading,rows)=>'<h3>'+heading+'</h3>'+(rows.length?rows.map(([k,v])=>'<div class="track-detail-row"><div class="track-detail-key">'+esc(k)+'</div><div class="track-detail-value">'+esc(v)+'</div></div>').join(''):'<p>Aucune information disponible.</p>');let html='<div class="track-detail-header"><h2>'+title+'</h2><button class="track-detail-close" onclick="closeTrackDetails()" aria-label="Fermer">×</button></div>'+section('Audio et lecture',trackDetailsRows('technical',s))+section('Tags complets',trackDetailsRows('tags',s));let el=document.getElementById('trackDetailOverlay');if(!el){el=document.createElement('div');el.id='trackDetailOverlay';el.className='track-detail-overlay';el.setAttribute('role','dialog');el.setAttribute('aria-modal','true');el.addEventListener('click',e=>{if(e.target===el)closeTrackDetails()});document.body.appendChild(el)}el.innerHTML='<div class="track-detail-dialog">'+html+'</div>';el.style.display='flex'}
let mpf3VolumeLast=null;
function previewMpf3Volume(v){const el=document.getElementById('mpf3-volume-value');if(el)el.textContent=String(v)+'%'}
async function syncMpf3Volume(){const line=document.getElementById('mpf3-volume');if(!line)return;try{const r=await fetch('/api/volume',{cache:'no-store'}),d=await r.json();if(!r.ok)throw Error(d.error||'Volume indisponible');const control=document.getElementById('mpf3-volume-range');line.setAttribute('aria-disabled',d.available?'false':'true');control.disabled=!d.available;if(d.available&&document.activeElement!==control){control.value=d.value;previewMpf3Volume(d.value)}else if(!d.available){document.getElementById('mpf3-volume-value').textContent='—'}mpf3VolumeLast=d}catch(e){line.setAttribute('aria-disabled','true');document.getElementById('mpf3-volume-range').disabled=true;document.getElementById('mpf3-volume-value').textContent='—'}}
async function commitMpf3Volume(value){try{const r=await fetch('/api/volume',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({value:Number(value)})});if(!r.ok)throw Error((await r.json()).error||'Volume refusé');await syncMpf3Volume()}catch(e){toastMsg('Volume : '+e.message);await syncMpf3Volume()}}
// Virtuoso 0.855: un seul sélecteur, partagé avec l'état réel de la destination.
// En développement : le moteur USB n'est pas annoncé comme sélectionné avant
// raccordement complet de la bibliothèque, commandes et gestion du DAC.
let mp3fQualityPopup=null,mp3fQualityAnchor=null,mp3fQualityRead=null,virtLocalEngine=null,virtEngineReadSerial=0;
const virtCastRenderMessage='En mode Cast, le rendu est géré par le lecteur de destination.';
function syncAudioQualityButtons(state){
 const q=document.getElementById('qualityAudioButton'),c=document.getElementById('castAudioButton');
 const remote=virtLocalEngine?virtLocalEngine.audio_output==='renderer':state&&state.audio_output==='renderer';
 const native=virtLocalEngine?virtLocalEngine.engine==='virtuoso':state&&state.audio_engine==='virtuoso';
 if(q){q.disabled=false;q.style.opacity=remote?'.35':'1';q.title=remote?virtCastRenderMessage:'Rendu';q.classList.toggle('on',!remote&&!!native)}
 if(c){c.disabled=!!native;c.style.opacity=native?'.35':'1';c.title=native?'Cast indisponible avec le moteur USB Virtuoso':'Choisir une destination audio';c.dataset.virtLabel=remote?'Local':'Cast';const label=document.getElementById('virt14CastLabel');if(label)label.textContent=c.dataset.virtLabel}
}
async function virtReadAudioEngine(signal){
 const serial=++virtEngineReadSerial;
 const r=await fetch('/api/audio-engine',{cache:'no-store',signal});
 if(!r.ok)throw Error('État indisponible');
 const state=await r.json();
 if(!state.ok||!['android','renderer'].includes(state.audio_output)||!['android','virtuoso'].includes(state.engine))throw Error('État indisponible');
 if(serial===virtEngineReadSerial&&!(signal&&signal.aborted)){virtLocalEngine=state;syncAudioQualityButtons(lastState||{})}
 return state;
}
function closeAudioQuality(restorePortrait=true){
 const popup=mp3fQualityPopup;
 if(!popup)return;
 const central=popup.parentElement&&popup.parentElement.id==='virt9651Central';
 mp3fQualityPopup=null;mp3fQualityAnchor=null;if(mp3fQualityRead){mp3fQualityRead.abort();mp3fQualityRead=null}popup.remove();virtReleaseLowerPopup(popup);
 if(restorePortrait&&central&&typeof virt9651Central!=='undefined'&&virt9651Central==='quality')virt9651Switch('cover');
}
async function openAudioQuality(ev){
 const anchor=ev&&ev.currentTarget;
 if(mp3fQualityPopup){const same=mp3fQualityAnchor===anchor;closeAudioQuality();if(same)return}
 const popup=document.createElement('div');popup.id='mp3f-quality-popup';
 Object.assign(popup.style,{position:'fixed',zIndex:'99999',background:'#171b20',color:'#f3f3f3',border:'1px solid #4b545b',borderRadius:'12px',padding:'12px',width:'min(330px,calc(100vw - 24px))',maxHeight:'65vh',overflowY:'auto',boxShadow:'0 12px 35px #000b'});
 const rect=anchor?anchor.getBoundingClientRect():{left:12,bottom:75,top:40};
 popup.style.left=Math.max(8,Math.min(rect.left,window.innerWidth-340))+'px';
 popup.style.top=(window.innerHeight-rect.bottom>=240?rect.bottom+6:Math.max(6,rect.top-266))+'px';
 document.body.appendChild(popup);mp3fQualityPopup=popup;mp3fQualityAnchor=anchor;
 const controller=new AbortController();mp3fQualityRead=controller;virtRegisterLowerPopup(popup,anchor);
 const title=document.createElement('div');title.textContent='Qualité audio';title.style.cssText='font-weight:750;margin:3px 0 10px';popup.appendChild(title);
 let state;
 try{state=await virtReadAudioEngine(controller.signal)}
 catch(e){if(mp3fQualityPopup===popup){popup.textContent='Qualité audio indisponible : '+e.message;virtPositionLowerPopup(popup,anchor)}return}
 if(mp3fQualityPopup!==popup)return;
 // Cast is consultation only. Never display the controller's local preference as the renderer's.
 if(state.audio_output==='renderer'){popup.textContent=virtCastRenderMessage;virtPositionLowerPopup(popup,anchor);return}
 let changing=false;
 const add=(value,label,detail,disabled)=>{
  const selected=state.engine===value;
  let btn=document.createElement('button');btn.type='button';btn.disabled=disabled;
  btn.style.cssText='display:block;width:100%;text-align:left;border:1px solid '+(selected?'#28a65c':'#444d56')+';background:'+(selected?'#153b29':'#232a30')+';color:white;border-radius:8px;padding:10px;margin:6px 0;'+(disabled?'opacity:.48;':'cursor:pointer;');
  let top=document.createElement('div');top.style.fontWeight='650';top.textContent=(selected?'✓  ':'')+label;
  let sub=document.createElement('div');sub.style.cssText='font-size:.78em;font-style:italic;opacity:.8;margin-top:3px;line-height:1.35';sub.textContent=detail;
  btn.append(top,sub);
  if(!disabled)btn.onclick=async()=>{
   if(changing||mp3fQualityPopup!==popup)return;
   changing=true;btn.disabled=true;
   try{
    // Recheck local authority before a deliberate selection if the destination has changed.
    const current=await virtReadAudioEngine(controller.signal);
    if(mp3fQualityPopup!==popup)return;
    if(current.audio_output!=='android'){popup.textContent=virtCastRenderMessage;return}
    if(value==='virtuoso'&&!['local','upnp'].includes(current.source_type)){throw Error('Sélectionne une bibliothèque Locale ou DLNA de FLAC.')}
    const r=await fetch('/api/audio-engine',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({engine:value})});
    const d=await r.json();if(!r.ok||!d.ok)throw Error(d.error||'Moteur indisponible');
    if(mp3fQualityPopup===popup)closeAudioQuality();
    virtLocalEngine=null;void virtReadAudioEngine().catch(()=>{});
    toastMsg(value==='virtuoso'?'Moteur Virtuoso sélectionné — DAC USB requis':'Moteur Android sélectionné');
    update();
   }catch(e){if(mp3fQualityPopup===popup){btn.disabled=false;toastMsg('Qualité audio : '+e.message)}}
   finally{changing=false}
  };
  popup.appendChild(btn)
 };
 add('android','Moteur Android','Lecture standard : sortie audio gérée par Android.',false);
 add('virtuoso','Moteur Virtuoso','Lecture USB native : FLAC locaux ou DLNA, fréquence originale, sans conversion volontaire.',!['local','upnp'].includes(state.source_type));
 if(!['local','upnp'].includes(state.source_type)){
  let msg=document.createElement('p');msg.textContent='Pour le moteur Virtuoso, sélectionne une bibliothèque Locale ou DLNA de FLAC.';
  msg.style.cssText='font-size:.8em;opacity:.72';popup.appendChild(msg)
 }
 virtPositionLowerPopup(popup,anchor);
}
document.addEventListener('click',e=>{if(mp3fQualityPopup&&!mp3fQualityPopup.contains(e.target)&&!e.target.closest('[onclick*="openAudioQuality"]'))closeAudioQuality()},true);
let mp3fCastPopup=null,mp3fCastAnchor=null,mp3fCastDiscovery=null;
function closeCastDestinations(rearm=true){
 const popup=mp3fCastPopup;if(!popup)return;
 mp3fCastPopup=null;mp3fCastAnchor=null;
 if(mp3fCastDiscovery){clearTimeout(mp3fCastDiscovery.timer);mp3fCastDiscovery.controller.abort();mp3fCastDiscovery=null}
 popup.remove();virtReleaseLowerPopup(popup,rearm);
}
async function openCastDestinations(ev){
  if((virtLocalEngine?virtLocalEngine.engine:lastState&&lastState.audio_engine)==='virtuoso'){toastMsg('Repasse au moteur Android pour utiliser Cast');return}
  if(mp3fCastPopup){closeCastDestinations();return}
  const anchor=(ev&&ev.currentTarget)||document.querySelector('.art-tool[onclick*="openCastDestinations"]');
  const popup=document.createElement('div');popup.id='mp3f-cast-popup';
  Object.assign(popup.style,{position:'fixed',zIndex:'99999',background:'#171b20',color:'#f3f3f3',border:'1px solid #4b545b',borderRadius:'12px',padding:'12px',minWidth:'230px',maxWidth:'min(340px,calc(100vw - 24px))',maxHeight:'65vh',overflowY:'auto',boxShadow:'0 12px 35px #000b'});
  popup.innerHTML='<div style="font-weight:750;margin:3px 0 10px">Destination audio</div><div>Recherche des destinations…</div>';
  document.body.appendChild(popup);mp3fCastPopup=popup;mp3fCastAnchor=anchor;virtRegisterLowerPopup(popup,anchor);
  const rect=anchor?anchor.getBoundingClientRect():{left:12,right:220,bottom:75,top:40};
  popup.style.left=Math.max(8,Math.min(rect.left,window.innerWidth-345))+'px';
  const availableBelow=Math.max(0,window.innerHeight-rect.bottom-14);
  const availableAbove=Math.max(0,rect.top-14);
  const placeBelow=availableBelow>=Math.min(260,availableAbove);
  const space=placeBelow?availableBelow:availableAbove;
  popup.style.maxHeight=Math.max(100,space)+'px';
  popup.style.overflowY='auto';popup.style.overscrollBehavior='contain';popup.style.touchAction='pan-y';
  popup.style.top=(placeBelow?rect.bottom+6:Math.max(6,rect.top-Math.min(420,space)-6))+'px';
  virtPositionLowerPopup(popup,anchor);
  const escapeHtml=x=>String(x??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const btnStyle='display:block;width:100%;text-align:left;border:1px solid #444d56;background:#232a30;color:white;border-radius:8px;padding:10px;margin:5px 0;cursor:pointer';
  try{
    // Le choix local reste accessible même en cas d'échec de découverte UPnP.
    const controller=new AbortController();
    const timeout=setTimeout(()=>controller.abort(),2500);
    const discovery={controller,timer:timeout};mp3fCastDiscovery=discovery;
    let d={audio_output:'android',renderers:[],selected_renderer:null};
    let discoveryError=false;
    try{
      const response=await fetch('/api/upnp-devices',{cache:'no-store',signal:controller.signal});
      if(!response.ok)throw Error('Découverte UPnP indisponible');
      d=await response.json();
    }catch(err){discoveryError=true;}
    finally{clearTimeout(timeout);if(mp3fCastDiscovery===discovery)mp3fCastDiscovery=null}
    if(mp3fCastPopup!==popup)return;
    popup.innerHTML='<div style="font-weight:750;margin-bottom:8px">Destination audio</div><div style="opacity:.68;font-size:.78em">Lecture locale</div>';
    const add=(label,active,action,disabled=false)=>{
      const b=document.createElement('button');b.type='button';b.style.cssText=btnStyle+(active?';border:2px solid #28a65c;background:#153b29':'');
      b.textContent=(active?'✓  ':'')+label;b.disabled=disabled;if(disabled)b.style.opacity='.45';
      if(!disabled)b.onclick=async e=>{e.stopPropagation();b.disabled=true;try{await action();if(mp3fCastPopup===popup)closeCastDestinations();virtLocalEngine=null;void virtReadAudioEngine().catch(()=>{});syncMpf3Volume();}catch(err){b.disabled=false;alert('Destination : '+err.message)}};
      popup.appendChild(b);
    };
    const post=async(path,data)=>{let r=await fetch(path,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)});if(!r.ok){let j=await r.json().catch(()=>({}));throw Error(j.error||'Sélection refusée')}};
    add('Lecteur Android',d.audio_output==='android',()=>post('/api/audio-output',{output:'android'}));
    if(discoveryError){const notice=document.createElement('div');notice.textContent='Découverte réseau indisponible — le lecteur local reste accessible.';notice.style.cssText='opacity:.75;font-size:.82em;padding:6px 0';popup.appendChild(notice);}
    // La sélection du moteur USB natif appartient désormais à « Qualité audio ».
    const header=document.createElement('div');header.textContent='Lecture distante';header.style.cssText='opacity:.68;font-size:.78em;margin-top:12px';popup.appendChild(header);
    const did=x=>x.udn||x.location||'';
    if(!(d.renderers||[]).length){const msg=document.createElement('div');msg.textContent='Aucun renderer UPnP découvert';msg.style.opacity='.7';popup.appendChild(msg)}
    (d.renderers||[]).forEach(x=>add(x.name||'Renderer UPnP',d.audio_output==='renderer'&&did(x)===did(d.selected_renderer||{}),()=>post('/api/upnp-select',{kind:'renderer',ident:did(x)})));
    const refresh=document.createElement('button');refresh.textContent='Actualiser les appareils';refresh.style.cssText=btnStyle;
    refresh.onclick=async()=>{
      if(mp3fCastPopup!==popup)return;
      refresh.disabled=true;
      try{
       await post('/api/upnp-scan',{});
       if(mp3fCastPopup!==popup)return;
       // Replace the popup synchronously, without a timer or detached event anchor.
       closeCastDestinations(false);void openCastDestinations({currentTarget:anchor});
       if(!mp3fCastPopup)virtLowerReset();
      }catch(err){if(mp3fCastPopup===popup){refresh.disabled=false;alert('Destination : '+err.message)}}
    };popup.appendChild(refresh);virtPositionLowerPopup(popup,anchor);
  }catch(err){if(mp3fCastPopup===popup)popup.textContent='Erreur : '+err.message}
}
document.addEventListener('click',e=>{if(mp3fCastPopup&&!mp3fCastPopup.contains(e.target)&&!e.target.closest('[onclick*="openCastDestinations"]'))closeCastDestinations()},true);

function closeTrackDetails(){let el=document.getElementById('trackDetailOverlay');if(el)el.remove()}
function applyPlayerVisualMode(){let shell=document.getElementById('playerVisualShell'),btn=document.getElementById('playerVisualToggle');if(!shell)return;let vu=playerVisualMode==='vu';document.body.classList.toggle('virt-vu-mode',vu);shell.classList.toggle('vu-on',vu);if(btn){btn.textContent='VU-mètres';btn.title=vu?'Afficher la pochette':'Afficher les VU-mètres';btn.classList.toggle('on',vu);btn.setAttribute('aria-pressed',String(vu));btn.setAttribute('aria-label',btn.title)}if(vu){loadVuPower();applyVuPower();applyVuCoverColor();ensureVuEnvelope(lastState||{});startVuAnimation()}}
function togglePlayerVisual(){playerVisualMode=playerVisualMode==='vu'?'cover':'vu';try{localStorage.setItem(playerVisualStorageKey(),playerVisualMode)}catch(e){}applyPlayerVisualMode();updateVuTech(lastState||{})}
function fmtLastPlayed(ts){ts=Number(ts)||0;if(!ts)return 'Jamais';try{return new Date(ts*1000).toLocaleDateString('fr-FR')}catch(e){return '—'}}
// 0.952 — Analysis feedback is a transient notification, not a permanent overlay.
let vuStatusHideTimer=null,vuStatusLastText='',vuStatusLastElement=null;
function setVuStatus(txt){
 const el=document.getElementById('vuAnalysisStatus');
 if(!el)return;
 const msg=String(txt||'');
 if(!msg){
  clearTimeout(vuStatusHideTimer);vuStatusHideTimer=null;
  el.textContent='';el.hidden=true;vuStatusLastText='';vuStatusLastElement=el;
  return;
 }
 // Repeated envelope polls must not re-show or extend the same notification.
 if(msg===vuStatusLastText&&el===vuStatusLastElement)return;
 clearTimeout(vuStatusHideTimer);
 vuStatusLastText=msg;vuStatusLastElement=el;
 el.textContent=msg;el.hidden=false;
 vuStatusHideTimer=setTimeout(()=>{
  if(el===vuStatusLastElement){el.hidden=true;el.textContent=''}
  vuStatusHideTimer=null;
 },4000);
}
function decodeVuData(b64){let raw=atob(b64||''),a=new Uint8Array(raw.length);for(let i=0;i<raw.length;i++)a[i]=raw.charCodeAt(i)&255;return a}
async function ensureVuEnvelope(s,force=false){if(playerVisualMode!=='vu'||vuEnvelopeLoading||!s||!s.active)return;let key=[s.album_id||'',s.index||0,s.title||'',s.duration||0].join('|');if(!force&&vuEnvelope&&vuEnvelopeKey===key)return;vuEnvelopeLoading=true;try{let d=await fetch('/api/vu-envelope',{cache:'no-store'}).then(r=>r.json());vuEnvelopeStatus=d.status||'idle';if(d.ready&&d.data){vuEnvelope={hz:Number(d.hz)||10,data:decodeVuData(d.data),points:Number(d.points)||0,duration:Number(d.duration)||0};vuEnvelopeKey=key;resetVuGhost();setVuStatus('Signal analysé')}else{if(vuEnvelopeKey!==key){vuEnvelope=null;vuEnvelopeKey=key}setVuStatus(d.status==='queued'?'Analyse en attente…':d.status==='error'?'Analyse indisponible':'Analyse du signal…');setTimeout(()=>ensureVuEnvelope(lastState||{},true),d.status==='queued'?1400:900)}}catch(e){vuEnvelopeStatus='error';setVuStatus('Analyse indisponible')}finally{vuEnvelopeLoading=false}}
function updateVuTech(s){if(view!=='album')return;let same=!!(s&&s.active&&albumInfo&&s.album_id===albumInfo.album_id);let get=(id,val)=>{let e=document.getElementById(id);if(e){e.textContent=val==='—'?'':val;if(e.parentElement)e.parentElement.style.display=(!val||val==='—')?'none':''}};if(!same){get('vuCodec','—');get('vuBits','—');get('vuRate','—');get('vuBitrate','—');get('vuCount','—');get('vuLast','—');setVuStatus('');return}vuStatePos=Number(s.pos)||0;vuStateStamp=performance.now();get('vuCodec',s.codec||'—');get('vuBits',s.bits?(s.bits+' bit'):'—');get('vuRate',fmtRate(s.sample_rate));get('vuBitrate',s.bitrate?(s.bitrate+' kb/s'):'—');let pc=Number(s.play_count)||0;get('vuCount',pc+' fois');get('vuLast',fmtLastPlayed(s.last_played));if(playerVisualMode==='vu')ensureVuEnvelope(s)}
function vuByteToDb(v){v=Math.max(0,Math.min(255,Number(v)||0));return -60+(v/255)*60}
/* APK_058 : course symetrique de 114 degres, pivot abaisse ;
   dBFS 0 reste en butee. RMS predominant ; ghost pilote par le peak. */
function vuDbToAngle(db){const pts=[[-60,0],[-40,.07],[-30,.22],[-20,.50],[-10,.79],[-4,.93],[0,1]];let n=0;if(db>=0)n=1;else if(db<=-60)n=0;else for(let i=0;i<pts.length-1;i++){let a=pts[i],b=pts[i+1];if(db>=a[0]&&db<=b[0]){n=a[1]+(b[1]-a[1])*(db-a[0])/(b[0]-a[0]);break}}return -57+n*114}
function vuAngle(rmsByte,peakByte){return vuDbToAngle(.9*vuByteToDb(rmsByte)+.1*vuByteToDb(peakByte))}
let vuGhostState={L:{floor:-60,peak:-60,until:0,cooldown:0,last:-1},R:{floor:-60,peak:-60,until:0,cooldown:0,last:-1}};
let vuPaintStamp=0,vuSampleKey='',vuSampleLastPos=0;
function resetVuGhost(){for(const ch of ['L','R']){vuGhostState[ch]={floor:-60,peak:-60,until:0,cooldown:0,last:-1};let el=document.getElementById('vuGhost'+ch);if(el)el.style.opacity='0'}}
function paintVuGhost(ch,peakDb,t,enabled){let e=document.getElementById('vuGhost'+ch);if(!e)return;
 let g=vuGhostState[ch];if(!enabled){e.style.opacity='0';return}
 // Minimum glissant : remonte peu a peu mais suit immediatement les baisses.
 if(g.last<0){g.floor=peakDb;g.last=t}else{let dt=Math.max(0,t-g.last);g.floor=Math.min(peakDb,g.floor+dt*.018);g.last=t}
 if(peakDb-g.floor>=6&&t>=g.cooldown){g.peak=peakDb;g.until=t+1500;g.cooldown=t+2600}
 else if(g.until>t&&peakDb>g.peak)g.peak=peakDb;
 let remaining=g.until-t;
 const opacity=remaining>500?.65:remaining>0?.65*remaining/500:0;
 e.style.opacity=opacity.toFixed(3);
 if(opacity>0)e.style.setProperty('--needle',vuDbToAngle(g.peak).toFixed(1)+'deg');
}
function startVuAnimation(){if(vuAnimStarted)return;vuAnimStarted=true;
 const tick=t=>{requestAnimationFrame(tick);if(t-vuPaintStamp<75)return;vuPaintStamp=t;
 let l=document.getElementById('vuNeedleL'),r=document.getElementById('vuNeedleR');if(!l||!r)return;
 let s=lastState||{},playing=!!(s.active&&s.transport==='PLAYING'&&playerVisualMode==='vu'&&vuPowerOn);
 let key=[s.album_id||'',s.index||0,s.title||''].join('|');
 if(key!==vuSampleKey||Number(s.pos)<vuSampleLastPos-1.5){vuSampleKey=key;resetVuGhost()}
 vuSampleLastPos=Number(s.pos)||0;
 let targetL=-57,targetR=-57,dbL=-60,dbR=-60,have=false;
 if(playing&&vuEnvelope&&vuEnvelope.data&&vuEnvelope.points>0){
  let pos=vuStatePos+Math.max(0,(t-vuStateStamp)/1000),maxSec=(vuEnvelope.points-1)/vuEnvelope.hz;
  if(pos<=maxSec+.05){let f=Math.max(0,Math.min(vuEnvelope.points-1,pos*vuEnvelope.hz)),i0=Math.floor(f),i1=Math.min(vuEnvelope.points-1,i0+1),a=f-i0,o0=i0*4,o1=i1*4;
   let rl=vuEnvelope.data[o0]*(1-a)+vuEnvelope.data[o1]*a,rr=vuEnvelope.data[o0+1]*(1-a)+vuEnvelope.data[o1+1]*a,pl=vuEnvelope.data[o0+2]*(1-a)+vuEnvelope.data[o1+2]*a,pr=vuEnvelope.data[o0+3]*(1-a)+vuEnvelope.data[o1+3]*a;
   targetL=vuAngle(rl,pl);targetR=vuAngle(rr,pr);dbL=vuByteToDb(pl);dbR=vuByteToDb(pr);have=true;
  }else{setVuStatus('Analyse VU incomplète');}
 }
 let kL=targetL>vuNeedleNowL?.38:.105,kR=targetR>vuNeedleNowR?.38:.105;
 vuNeedleNowL+=(targetL-vuNeedleNowL)*kL;vuNeedleNowR+=(targetR-vuNeedleNowR)*kR;
 l.style.setProperty('--needle',vuNeedleNowL.toFixed(1)+'deg');r.style.setProperty('--needle',vuNeedleNowR.toFixed(1)+'deg');
 paintVuGhost('L',dbL,t,playing&&have);paintVuGhost('R',dbR,t,playing&&have);
 };requestAnimationFrame(tick)
}

let virtPlayerCoverResizeObserver=null;
function virtFitPlayerCover(){
 const row=document.querySelector('body.fp-album-view .cover-nav-row');
 if(!row||!document.getElementById('playerVisualShell'))return;
 const w=row.clientWidth,h=row.clientHeight;
 if(w<60||h<60)return;
 const size=Math.max(60,Math.min(640,w-12,h-12));
 row.style.setProperty('--virt-player-cover-size',size+'px');
}
function virtWatchPlayerCover(){
 if(virtPlayerCoverResizeObserver){virtPlayerCoverResizeObserver.disconnect();virtPlayerCoverResizeObserver=null;}
 const row=document.querySelector('body.fp-album-view .cover-nav-row');
 if(!row)return;
 virtPlayerCoverResizeObserver=new ResizeObserver(()=>virtFitPlayerCover());
 virtPlayerCoverResizeObserver.observe(row);
 requestAnimationFrame(()=>virtFitPlayerCover());
}
function renderAlbum(){virtCloseLowerPanel();if(virtDiscographyActive)virtDiscographyClose();setMainViewClass('album');if(adaptiveMode!=='off'&&albumInfo&&albumInfo.art)applyAdaptiveFromArt(albumInfo.art);else applyPlayerPalette(null);setHeaderBrand(albumInfo.artist||'FredPlayer');let albumLine=(albumInfo.year?esc(albumInfo.year)+' — ':'')+esc(albumInfo.album);setHeaderAlbum((albumInfo.year?albumInfo.year+' — ':'')+(albumInfo.album||''));crumb.textContent='';content.innerHTML=`<div class="mobile-player-topnav"><button class="tab" onclick="contextualAlbums()">Albums</button><span class="mobile-nav-gap" aria-hidden="true"></span><button class="tab" onclick="artists()">Artistes</button><button class="tab" onclick="filtersSoon()">Filtres</button></div><div class="player-layout"><section class="left"><div class="mode-row"><div id="pstate" class="state">STOPPED</div></div><div class="cover-nav-row"><div id="playerVisualShell" class="cover-shell"><img id="playerCover" class="cover" draggable="false" src="${esc(albumInfo.art)}"><div id="vuView" class="vu-view" aria-label="VU-mètre analogique"><button id="vuColor" class="vu-color on" onclick="toggleVuColor(event)" title="Couleurs VU basées sur la pochette"><svg viewBox="0 0 32 32" width="17" height="17" fill="none" stroke="currentColor" stroke-width="2"><circle cx="16" cy="16" r="12"/><path d="M16 4a12 12 0 0 0 0 24c3 0 3-5 6-6s6-2 6-6"/><circle cx="11" cy="10" r="1"/><circle cx="20" cy="10" r="1"/></svg></button><div id="vuAnalysisStatus" class="vu-analysis-status"></div><div class="vu-meter"><div class="vu-scale"><span class="s1">−40</span><span class="s2">−30</span><span class="s3">−20</span><span class="s4">−10</span><span class="s5">0</span></div><div class="vu-red"></div><div id="vuGhostL" class="vu-needle vu-ghost"></div><div id="vuNeedleL" class="vu-needle"></div><div class="vu-channel">L</div><div class="vu-brand">MPF3</div></div><div id="vuTech" class="vu-tech"><div class="vu-tech-item"><div class="k">Format</div><div id="vuCodec" class="v">—</div></div><div class="vu-tech-item"><div class="k">Résolution</div><div id="vuBits" class="v">—</div></div><div class="vu-tech-item"><div class="k">Fréquence</div><div id="vuRate" class="v">—</div></div></div><div class="vu-meter"><div class="vu-scale"><span class="s1">−40</span><span class="s2">−30</span><span class="s3">−20</span><span class="s4">−10</span><span class="s5">0</span></div><div class="vu-red"></div><div id="vuGhostR" class="vu-needle vu-ghost"></div><div id="vuNeedleR" class="vu-needle"></div><div class="vu-channel r">R</div><div class="vu-brand">MPF3</div></div></div></div><div id="virtDiscographyWall" class="virt-discography-wall" hidden aria-label="Discographie de l’artiste"></div><div class="art-tools"></div><div class="mobile-cover-controls"><div class="mobile-mode-choices"><button id="mobileModeNormal" class="tab mobile-mode-btn" onclick="setPlaybackMode('normal')">Lecture normale</button><button id="mobileModeGapless" class="tab mobile-mode-btn" onclick="setPlaybackMode('gapless')">Lecture Gapless</button></div><div class="mobile-side-choices"><button id="mobileQueueBtn" class="tab queue-window read-ready" onclick="toggleReadPurge()" title="File d’attente">File d’attente</button><button id="mobileTabLyrics" class="tab" onclick="showSide('lyrics')" disabled title="Vérification des paroles…">Paroles</button></div></div></div><div class="meta"><div id="virt15TrackTitle" class="virt15-live-title" aria-label="Piste en cours"></div><div id="virt14TrackTech" class="virt14-tracktech" aria-label="Informations techniques de la piste"></div><div id="gaplessPrep" class="gapless-prep"><div id="gaplessPrepTitle" class="gapless-prep-title"></div><div id="gaplessPrepDetail" class="gapless-prep-detail"></div><button id="listenNow" class="listen-now" onclick="listenNow(event)" style="display:none">Écouter maintenant avec un petit blanc</button></div></div></section><div class="divider"></div><section class="side"><div id="sidepanel" class="panel"></div></section></div>`;virtPlacePlayerVolume();virtPlacePlayerActions();renderSide();setupPlayerPanelScroll();updateLyricsAvailability(true);renderPlaybackBasics(lastState||{});loadPlayerVisualMode();applyPlayerVisualMode();virtWatchPlayerCover();applyVuCoverColor();updateVuTech(lastState||{});syncMpf3Volume();virt9651ApplyPlayer();virt14SetText(document.getElementById('virt15TrackTitle'),virt15PlayingTitle(lastState));virt14SetText(document.getElementById('virt14TrackTech'),virt14TrackTechText(lastState))}
function showSide(m){if(m==='lyrics'&&!lyricsAvailable)return;sideMode=m;if(m==='lyrics'){lyricsIndex=-1;lyricsAlbumId=''}renderSide();let ml=document.getElementById('mobileTabLyrics');if(ml)ml.classList.toggle('on',m==='lyrics');let p=document.getElementById('sidepanel');if(p)p.scrollTop=0;document.body.classList.remove('player-scroll-compact');setupPlayerPanelScroll()}
/* Navigation is presentation only. The Renderer owns its queue. */
function virt14Active(s){return !!(s&&s.active&&['PLAYING','PAUSED_PLAYBACK','TRANSITIONING'].includes(s.transport))}
function virt14HasLoaded(s){return !!(s&&s.transport==='STOPPED'&&Number(s.count)>0&&s.album_id)}
function virt14Direction(s){
 if(!s)return 'unknown';
 // Incoming states contain a sentinel; outgoing Queue v1 carries audio_output=renderer.
 if(s.external_renderer&&s.audio_output==='renderer')return 'outgoing';
 if(s.external_renderer&&(s.album_id==='__virtuoso_external_renderer__'||s.album_id==='__virtuoso_usb_upnp__'||s.usb_native||s.uri))return 'incoming';
 if(s.external_renderer)return 'unknown';
 if(s.external||s.audio_output==='renderer')return 'outgoing';
 return 'local';
}
function virt14CatalogAlbum(id){return !!id&&!String(id).startsWith('__')}
function virt14VerifiedPlaying(s,info){
 if(!virt14Active(s)||!info||!Array.isArray(info.tracks)||!s.album_id||String(s.album_id)!==String(info.album_id)||virt14Direction(s)==='incoming'||virt14Direction(s)==='unknown'||s.external)return false;
 const idx=virt14Index(s.index,info.tracks.length);
 if(idx<0||Number(s.count)!==info.tracks.length||!virt14SameTitle(s.title,info.tracks[idx].title))return false;
 if(virt14CatalogAlbum(info.album_id)&&s.album&&info.album&&!virt14SameTitle(s.album,info.album))return false;
 const a=Number(s.duration),b=Number(info.tracks[idx].duration);
 if(a>0&&b>0&&Math.abs(a-b)>2&&s.mode!=='gapless')return false;
 if(virt14Direction(s)==='outgoing'&&s.external_renderer){
  // The controller projection has no queue revision or URI. Require unique,
  // compatible metadata as well as the album ID/count/index; reject stale or
  // ambiguous identities instead of treating STATE as authoritative.
  if(!virt14CatalogAlbum(info.album_id)||!virt14SameTitle(s.album,info.album))return false;
  if(info.tracks.filter(t=>virt14SameTitle(t.title,s.title)).length!==1)return false;
  const a=Number(s.duration),b=Number(info.tracks[idx].duration);
  if(a>0&&b>0&&Math.abs(a-b)>2)return false;
  if(!virt14SameTitle(s.artist,info.artist)&&!(a>0&&b>0&&Math.abs(a-b)<=2))return false;
 }
 return true;
}
async function returnToNowPlaying(){
 const state=lastState;if(!virt14Active(state)){toastMsg('Aucune lecture en cours');return}
 const gen=++virtPresentationGeneration;
 if(virt14Direction(state)==='incoming'||virt14Direction(state)==='unknown'||state.external){virt14RenderUnmatched(state);return}
 try{
  const info=await virt14ReadLoadedAlbum('/api/show-playing',{},gen);
  if(gen!==virtPresentationGeneration)return;
  const current=lastState;
  if(!virt14Active(current))return;
  if(!virt14VerifiedPlaying(current,info)){virt14RenderUnmatched(current);return}
  albumInfo=info;virtPlayingAlbum=info;albumId=info.album_id;
  view='album';bottomnav.style.display='none';sideMode='playlist';renderAlbum();virt14SyncContext(current);
 }catch(e){if(gen===virtPresentationGeneration&&virt14Active(lastState))virt14RenderUnmatched(lastState)}
}
async function virtOpenPlayingAlbum(){
 const s=lastState;if(!virt14Active(s))return;
 if(virt14Direction(s)==='incoming'){await showRendererQueue();return}
 let info=virt14VerifiedPlaying(s,virtPlayingAlbum)?virtPlayingAlbum:(virt14VerifiedPlaying(s,albumInfo)?albumInfo:null);
 if(info&&virt14CatalogAlbum(info.album_id)){await virtOpenPortraitAlbum(info.album_id,{scroll:true});return}
 if(info&&info.album_id==='__mp3f_playlist__'){await openPlaylist();return}
 toastMsg('Album de la piste en cours non identifié');
}
function virt14RenderUnmatched(s){
 if(!virt14Active(s))return;
 ++virtPresentationGeneration;
 view='playing-remote';bottomnav.style.display='none';sideMode='playlist';albumId=null;
 setMainViewClass('album');setHeaderBrand(s.artist||'Virtuoso');setHeaderAlbum(s.album||'Lecture en cours');
 content.innerHTML='<section class="virt14-remote-current"><div id="virt14RemoteArtist"></div><div id="virt14RemoteAlbum"></div><img id="virt14RemoteCover" alt="Pochette de la piste en cours" hidden><div id="virt14RemoteVolume" class="virt9651-volume"></div><strong id="virt14RemoteTitle" class="virt15-live-title"></strong><div id="virt14RemoteTech" class="virt14-tracktech"></div><div class="cs">Piste en cours · album non identifié dans le catalogue</div></section>';
 const volume=document.getElementById('mpf3-volume'),slot=document.getElementById('virt14RemoteVolume');if(volume&&slot)slot.appendChild(volume);
 virt14RefreshCurrentView(s);virt14PlaceContextControls();virt14SyncContext(s);void syncMpf3Volume();
}

async function addTrackToPlaylist(i,ev){if(ev){ev.preventDefault();ev.stopPropagation()}let r=await fetch('/api/playlist/add',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({index:Number(i)})});let d={};try{d=await r.json()}catch{}if(!r.ok){toastMsg(d.error||'Ajout impossible');return}toastMsg('Ajouté à la Playlist')}
async function fetchPlaylist(){let [r,c]=await Promise.all([fetch('/api/playlist',{cache:'no-store'}),fetch('/api/playlist/context',{cache:'no-store'})]);playlistItems=r.ok?await r.json():[];playlistContext=c.ok?await c.json():{id:'',name:'',dirty:false,count:playlistItems.length};return playlistItems}
function updatePlaylistPlaybackState(s){
    if(!(s&&s.active&&s.album_id==='__mp3f_playlist__'&&s.playlist_pid))return;
    const pid=Number(s.playlist_pid);
    if(playlistCurrentPid!=null&&playlistCurrentPid!==pid)playlistPlayedPids.add(Number(playlistCurrentPid));
    playlistCurrentPid=pid;
}
function paintPlaylistPlaybackState(){
    document.querySelectorAll('.playlist-row[data-pid]').forEach(row=>{
        const pid=Number(row.dataset.pid),current=(playlistCurrentPid!=null&&pid===Number(playlistCurrentPid));
        row.classList.toggle('playlist-current',current);
        row.classList.toggle('playlist-past',!current&&playlistPlayedPids.has(pid));
    });
}
function syncPlaylistPlayerView(s){
    if(!(view==='album'&&albumInfo&&albumInfo.album_id==='__mp3f_playlist__'&&s&&s.active&&s.album_id==='__mp3f_playlist__'))return;
    const img=document.getElementById('playerCover');
    if(img&&s.art&&img.getAttribute('src')!==s.art)img.src=s.art;
    if(s.art){albumInfo.art=s.art;if(adaptiveMode!=='off')applyAdaptiveFromArt(s.art)}
    if(s.albumartist||s.artist)setHeaderBrand(s.albumartist||s.artist);
    setHeaderAlbum(s.album||'Playlist');
    const nowArtist=document.getElementById('playerNowArtist');
    const nowAlbum=document.getElementById('playerNowAlbum');
    if(nowArtist)nowArtist.textContent=s.albumartist||s.artist||'';
    if(nowAlbum)nowAlbum.textContent=s.album||'';
}
function playlistRow(x,i){return `<div class="playlist-row" data-pid="${x.pid}"><button type="button" class="playlist-drag" title="Réorganiser" aria-label="Réorganiser ${esc(x.title)}">↕</button><button type="button" class="playlist-main" onclick="playPlaylist(${i})"><span class="playlist-num">${i+1}</span><span class="playlist-text"><strong>${esc(x.title)}</strong><small>${esc(x.artist||'')}${x.album?' · '+esc(x.album):''}</small></span><span class="playlist-dur">${fmt(x.duration)}</span></button><button type="button" class="playlist-remove" onclick="removePlaylist(${x.pid},event)" title="Retirer de la Playlist" aria-label="Retirer ${esc(x.title)}">×</button></div>`}
function renderPlaylistView(){setMainViewClass('playlist');let pname=(playlistContext&&playlistContext.name)||'Playlist';setHeaderBrand(pname);setHeaderAlbum('');crumb.textContent='';bottomnav.style.display='';let body=playlistItems.length?playlistItems.map(playlistRow).join(''):'<div class="playlist-empty">Ta Playlist est vide.<br><small>Ajoute des pistes avec le bouton ＋ placé après leur durée.</small></div>';let play=playlistItems.length?'<div style="display:flex;gap:8px;flex-wrap:wrap"><button class="btn" onclick="playPlaylist(0,\'normal\')">Lecture normale</button><button class="btn" onclick="playPlaylist(0,\'gapless\')">Lecture Gapless</button></div>':'';let label=esc((playlistContext&&playlistContext.name)||'Playlist de travail');let dirty=(playlistContext&&playlistContext.dirty)?'<span class="dirty-dot" title="Modifications non enregistrées"></span>':'';content.innerHTML=`<div class="playlist-page"><div class="playlist-head"><div><div class="playlist-name"><h2>${label}</h2>${dirty}</div><p>${playlistItems.length} piste${playlistItems.length>1?'s':''} · ordre de lecture de haut en bas</p></div><div class="playlist-toolbar"><button class="btn" onclick="newPlaylist()">Nouvelle</button><button class="btn" onclick="saveCurrentPlaylist()">Enregistrer</button><button class="btn" onclick="openSavedPlaylists()">Ouvrir</button></div></div><div style="margin:0 0 14px">${play}</div><div id="playlistList" class="playlist-list">${body}</div></div>`;setupPlaylistDrag();paintPlaylistPlaybackState()}
async function openPlaylist(){const gen=++virtPresentationGeneration;view='playlist';navState('playlist');await fetchPlaylist();if(gen===virtPresentationGeneration&&view==='playlist')renderPlaylistView()}
async function removePlaylist(pid,ev){if(ev){ev.preventDefault();ev.stopPropagation()}let r=await fetch('/api/playlist/remove',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({pid})});let d={};try{d=await r.json()}catch{}if(!r.ok){toastMsg(d.error||'Suppression impossible');return}await fetchPlaylist();renderPlaylistView()}
async function newPlaylist(){if(playlistContext&&playlistContext.dirty&&!confirm('Cette Playlist contient des modifications non enregistrées. Créer quand même une nouvelle Playlist ?'))return;let r=await fetch('/api/playlist/clear',{method:'POST'});let d={};try{d=await r.json()}catch{}if(!r.ok){toastMsg(d.error||'Impossible de créer une nouvelle Playlist');return}await fetchPlaylist();renderPlaylistView();toastMsg('Nouvelle Playlist prête')}
async function clearPlaylist(){return newPlaylist()}
function askPlaylistName(initial=''){return new Promise(resolve=>{let old=document.getElementById('playlistNameDialog');if(old)old.remove();let back=document.createElement('div');back.id='playlistNameDialog';back.className='playlist-name-dialog-backdrop';back.innerHTML=`<div class="playlist-name-dialog" role="dialog" aria-modal="true" aria-labelledby="playlistNameTitle"><h3 id="playlistNameTitle">Enregistrer la playlist</h3><p>Choisis un nom pour retrouver facilement cette playlist.</p><input id="playlistNameInput" type="text" maxlength="120" autocomplete="off" placeholder="Nom de la playlist"><div class="playlist-name-dialog-actions"><button class="btn" id="playlistNameCancel">Annuler</button><button class="btn on" id="playlistNameSave">Enregistrer</button></div></div>`;document.body.appendChild(back);let input=back.querySelector('#playlistNameInput');input.value=initial||'';let done=v=>{back.remove();resolve(v)};back.querySelector('#playlistNameCancel').onclick=()=>done(null);back.querySelector('#playlistNameSave').onclick=()=>{let v=input.value.trim();if(!v){input.focus();return}done(v)};back.addEventListener('click',e=>{if(e.target===back)done(null)});input.addEventListener('keydown',e=>{if(e.key==='Enter'){e.preventDefault();back.querySelector('#playlistNameSave').click()}else if(e.key==='Escape'){e.preventDefault();done(null)}});setTimeout(()=>{input.focus();input.select()},30)})}
async function saveCurrentPlaylist(){if(!playlistItems.length){toastMsg('Playlist vide');return}let name=(playlistContext&&playlistContext.name)||'';if(!name){name=await askPlaylistName('');if(name===null)return}let r=await fetch('/api/playlist/save',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({name})});let d={};try{d=await r.json()}catch{}if(!r.ok){toastMsg(d.error||'Enregistrement impossible');return}playlistContext=d.context||playlistContext;renderPlaylistView();toastMsg('Playlist enregistrée')}
async function openSavedPlaylists(){const gen=++virtPresentationGeneration;let r=await fetch('/api/playlists',{cache:'no-store'}),d={};try{d=await r.json()}catch{}if(gen!==virtPresentationGeneration)return;savedPlaylists=(d.playlists||[]);renderSavedPlaylists()}
function renderSavedPlaylists(){setMainViewClass('playlist');setHeaderBrand('Playlists');setHeaderAlbum('');crumb.textContent='';let rows=savedPlaylists.length?savedPlaylists.map(x=>`<div class="saved-playlist-row"><button class="saved-playlist-main" onclick="loadSavedPlaylist('${esc(x.id)}')"><strong>${esc(x.name)}</strong><small>${x.count} piste${x.count>1?'s':''}</small></button><div class="saved-playlist-actions"><button class="btn" onclick="renameSavedPlaylist('${esc(x.id)}','${esc(String(x.name).replaceAll("'","&#39;"))}',event)">Renommer</button><button class="btn" onclick="deleteSavedPlaylist('${esc(x.id)}','${esc(String(x.name).replaceAll("'","&#39;"))}',event)">Supprimer</button></div></div>`).join(''):'<div class="playlist-empty">Aucune Playlist enregistrée pour le moment.</div>';content.innerHTML=`<div class="playlist-library"><div class="playlist-library-head"><button class="btn" onclick="openPlaylist()">← Retour</button><h2>Ouvrir une Playlist</h2></div><section class="saved-playlist-section"><h3>Playlists enregistrées</h3>${rows}</section><section class="saved-playlist-section"><h3>Playlists automatiques</h3><div class="automatic-reserved"><strong>Prévu pour la suite</strong><div class="auto-examples">Les plus joués · Les moins joués · Pas joués depuis X jours · Par genre…</div></div></section></div>`}
async function loadSavedPlaylist(id){if(playlistContext&&playlistContext.dirty&&!confirm('Les modifications de la Playlist actuelle ne sont pas enregistrées. Ouvrir une autre Playlist ?'))return;let r=await fetch('/api/playlist/load',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({id})}),d={};try{d=await r.json()}catch{}if(!r.ok){toastMsg(d.error||'Ouverture impossible');return}await fetchPlaylist();renderPlaylistView();toastMsg('Playlist ouverte')}
async function renameSavedPlaylist(id,oldName,ev){if(ev){ev.preventDefault();ev.stopPropagation()}let name=prompt('Nouveau nom :',oldName||'');if(name===null)return;name=name.trim();if(!name)return;let r=await fetch('/api/playlist/rename',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({id,name})}),d={};try{d=await r.json()}catch{}if(!r.ok){toastMsg(d.error||'Renommage impossible');return}await openSavedPlaylists();toastMsg('Playlist renommée')}
async function deleteSavedPlaylist(id,name,ev){if(ev){ev.preventDefault();ev.stopPropagation()}if(!confirm(`Supprimer la Playlist « ${name} » ?`))return;let r=await fetch('/api/playlist/delete-saved',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({id})}),d={};try{d=await r.json()}catch{}if(!r.ok||!d.ok){toastMsg(d.error||'Suppression impossible');return}await openSavedPlaylists();toastMsg('Playlist supprimée')}
async function playPlaylist(i,mode='normal'){playlistPlayedPids.clear();playlistCurrentPid=null;let r=await fetch('/api/playlist/play',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({index:Number(i),mode})});let d={};try{d=await r.json()}catch{}if(!r.ok){toastMsg(d.error||'Lecture impossible');return}toastMsg(mode==='gapless'?'Préparation Gapless de la Playlist…':'Lecture de la Playlist');setTimeout(update,150)}
async function savePlaylistOrder(){let order=[...document.querySelectorAll('.playlist-row')].map(x=>Number(x.dataset.pid));let r=await fetch('/api/playlist/reorder',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({order})});let d={};try{d=await r.json()}catch{}if(!r.ok){toastMsg(d.error||'Réorganisation impossible');await fetchPlaylist();renderPlaylistView();return false}playlistItems=order.map(pid=>playlistItems.find(x=>Number(x.pid)===pid)).filter(Boolean);document.querySelectorAll('.playlist-row').forEach((r,i)=>{let n=r.querySelector('.playlist-num');if(n)n.textContent=i+1;let b=r.querySelector('.playlist-main');if(b)b.setAttribute('onclick',`playPlaylist(${i})`)});return true}
function setupPlaylistDrag(){const list=document.getElementById('playlistList');if(!list)return;let row=null,handle=null,pid=null;const move=ev=>{if(!row)return;let el=document.elementFromPoint(ev.clientX,ev.clientY);let target=el&&el.closest?el.closest('.playlist-row'):null;if(target&&target!==row&&target.parentNode===list){let r=target.getBoundingClientRect();list.insertBefore(row,ev.clientY<r.top+r.height/2?target:target.nextSibling)}ev.preventDefault()};const end=async ev=>{if(!row)return;try{if(handle&&handle.releasePointerCapture&&pid!=null)handle.releasePointerCapture(pid)}catch{}row.classList.remove('dragging');row=null;handle=null;pid=null;document.removeEventListener('pointermove',move,true);document.removeEventListener('pointerup',end,true);document.removeEventListener('pointercancel',end,true);await savePlaylistOrder()};list.querySelectorAll('.playlist-drag').forEach(h=>h.addEventListener('pointerdown',ev=>{if(ev.button!=null&&ev.button!==0)return;row=h.closest('.playlist-row');handle=h;pid=ev.pointerId;row.classList.add('dragging');try{h.setPointerCapture(ev.pointerId)}catch{}document.addEventListener('pointermove',move,true);document.addEventListener('pointerup',end,true);document.addEventListener('pointercancel',end,true);ev.preventDefault();ev.stopPropagation()}))}
content.addEventListener('click',e=>{let add=e.target.closest('[data-add-track]');if(add){addTrackToPlaylist(Number(add.dataset.addTrack),e);return}let a=e.target.closest('.artist-card');if(a){let x=artistRows[Number(a.dataset.index)];if(x)albums(x.id,x.title);return}let b=e.target.closest('.album-card');if(b){let aid=b.dataset.albumId;let x=albumRows.find(r=>String(r.id)===String(aid));if(x){if(x.artist_id){artistId=x.artist_id;artistName=x.artist_name||x.artist||''}openAlbum(x.id)}return}let rj=e.target.closest('[data-renderer-jump]');if(rj){rendererJump(Number(rj.dataset.rendererJump));return}let t=e.target.closest('[data-track-index]');if(t){start(Number(t.dataset.trackIndex));return}})
function fmtTime(v){v=Math.max(0,Math.floor(Number(v)||0));let h=Math.floor(v/3600),m=Math.floor((v%3600)/60),sec=v%60;return h?`${h}:${String(m).padStart(2,'0')}:${String(sec).padStart(2,'0')}`:`${m}:${String(sec).padStart(2,'0')}`}
function renderPlaybackBasics(s){
    if(view!=='album'||!albumInfo)return;
    const switchButton=document.getElementById('virtPlaybackModeSwitch');
    if(switchButton){
      const isGapless=(albumInfo.mode||'normal')==='gapless';
      switchButton.textContent=isGapless?'Normal':'Gapless';
      switchButton.title=isGapless?'Passer en lecture normale':'Passer en lecture Gapless';
      switchButton.setAttribute('aria-label',switchButton.title);
    }
    const gp=document.getElementById('gaplessPrep'),gpt=document.getElementById('gaplessPrepTitle'),gpd=document.getElementById('gaplessPrepDetail'),ln=document.getElementById('listenNow');
    if(!gp||!gpt||!gpd||!ln)return;
    const pref=(albumInfo.mode||'normal');
    const mmn=document.getElementById('mobileModeNormal'),mmg=document.getElementById('mobileModeGapless');
    const dmn=document.getElementById('modeNormal'),dmg=document.getElementById('modeGapless');
    if(mmn)mmn.classList.toggle('on',pref==='normal');
    if(mmg)mmg.classList.toggle('on',pref==='gapless');
    if(dmn)dmn.classList.toggle('on',pref==='normal');
    if(dmg)dmg.classList.toggle('on',pref==='gapless');
    const ps=(s&&s.gapless_prepare_state)||(pref==='gapless'?'needed':'idle');
    const rn=(s&&s.renderer_name)||'CA1000T';
    const cachedNotice=!!(s&&s.gapless_start_cached&&Date.now()<gaplessCacheNoticeUntil);
    let show=false,cls=ps;
    ln.style.display='none';
    if(pref!=='gapless'){
        gp.className='gapless-prep';
        return;
    }
    if(cachedNotice){
        show=true;cls='cached';
        gpt.textContent='Lecture en mode gapless';
        gpd.textContent='Le fichier est en cache : la lecture devrait commencer rapidement.';
    }else if(ps==='preparing'){
        show=true;
        gpt.textContent='Gapless en préparation';
        const progressTitle=(s&&s.gapless_stitch_title)||'Analyse des pistes';
        const added=Math.max(0,Number(s&&s.gapless_stitch_added_seconds)||0);
        const total=Math.max(0,Number(s&&s.gapless_stitch_total_seconds)||0);
        const fmt=sec=>{const n=Math.floor(sec);return `${Math.floor(n/3600)}:${String(Math.floor(n/60)%60).padStart(2,'0')}:${String(n%60).padStart(2,'0')}`;};
        gpd.textContent=`Ajout de « ${progressTitle} » — ${fmt(added)} / ${fmt(total)}`;
        ln.style.display='inline-block';
    }else if(ps==='background'){
        show=true;
        gpt.textContent='Gapless en préparation';
        gpd.textContent=`${rn} lit maintenant avec un petit blanc ; le cache Gapless continue de se remplir.`;
    }else if(ps==='error'){
        show=true;
        gpt.textContent='Préparation Gapless interrompue';
        gpd.textContent=(s&&s.gapless_prepare_error)||'Erreur de préparation';
    }else if(ps==='needed'||ps==='idle'){
        // Avant lancement on ne montre rien : au clic, MP3F sait immédiatement
        // si la piste est en cache et affiche soit le message cache, soit la préparation.
        show=false;cls='needed';
        gpt.textContent='';
        gpd.textContent='';
    }
    // Etat READY normal : la préparation est terminée, le cadre disparaît.
    gp.className='gapless-prep '+cls+(show?' show':'');
}
let seekBusy=false;
function seekGaplessActive(s){return !!((s&&s.mode==='gapless')||(!s?.mode&&s?.album_id&&albumInfo&&s.album_id===albumInfo.album_id&&albumInfo.mode==='gapless'))}
function seekSpinnerOn(host,clientX,clientY){if(!host)return null;host.classList.add('seek-locked');let old=host.querySelector('.seek-spinner');if(old)old.remove();let r=host.getBoundingClientRect(),sp=document.createElement('span');sp.className='seek-spinner';sp.style.left=(clientX-r.left)+'px';sp.style.top=(clientY-r.top)+'px';host.appendChild(sp);return sp}
function seekSpinnerOff(host,sp){if(sp&&sp.remove)sp.remove();if(host)host.classList.remove('seek-locked')}
async function waitSeekResume(target){let deadline=Date.now()+12000;while(Date.now()<deadline){await new Promise(r=>setTimeout(r,350));try{let s=await fetch('/api/state',{cache:'no-store'}).then(r=>r.json());lastState=s;let p=Number(s.pos)||0;if(s.active&&Math.abs(p-target)<3.5)return true}catch(e){}}return false}
async function seekFromBar(ev){let s=lastState;if(!s||!s.active||!Number(s.duration))return;if(seekGaplessActive(s)){toastMsg('Seek ou Gapless ? Il faut choisir…');return}if(seekBusy)return;let b=ev.currentTarget||document.getElementById('progressbar');let r=b.getBoundingClientRect();let ratio=Math.max(0,Math.min(1,(ev.clientX-r.left)/Math.max(1,r.width)));let seconds=ratio*Number(s.duration);seekBusy=true;let sp=seekSpinnerOn(b,ev.clientX,ev.clientY);try{let resp=await fetch('/api/seek',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({seconds})});if(!resp.ok){let j={};try{j=await resp.json()}catch{}toastMsg(j.error||'Déplacement impossible sur ce renderer');return}if(typeof fill!=='undefined'&&fill)fill.style.width=(ratio*100)+'%';if(typeof pos!=='undefined'&&pos)pos.textContent=fmtTime(seconds);await waitSeekResume(seconds)}catch(e){toastMsg('Déplacement impossible')}finally{seekSpinnerOff(b,sp);seekBusy=false;update()}}
async function listenNow(ev){if(ev)ev.stopPropagation();let r=await fetch('/api/listen-now',{method:'POST'});if(!r.ok){toastMsg('Lecture immédiate impossible');return}toastMsg('Lecture immédiate lancée — préparation Gapless maintenue en cache');setTimeout(update,150)}
async function setPlaybackModeOnly(target){if(target!=='normal'&&target!=='gapless')return;let current=(albumInfo&&albumInfo.mode)||'normal';if(current!==target){await fetch('/api/mode',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({mode:target})});if(albumInfo)albumInfo.mode=target}renderPlaybackBasics(lastState||{});await update()}
async function setPlaybackMode(target){if(target!=='normal'&&target!=='gapless')return;let current=(albumInfo&&albumInfo.mode)||'normal';if(current!==target){await fetch('/api/mode',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({mode:target})});if(albumInfo)albumInfo.mode=target;renderPlaybackBasics(lastState||{})}await start(0)}
async function toggleMode(){let current=(albumInfo&&albumInfo.mode)||'normal';let target=current==='normal'?'gapless':'normal';await fetch('/api/mode',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({mode:target})});if(albumInfo)albumInfo.mode=target;renderPlaybackBasics(lastState||{});update()}
async function start(i){playingArtistId=artistId||playingArtistId;playingArtistName=artistName||(albumInfo&&albumInfo.artist)||playingArtistName;let r=await fetch('/api/start',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({index:i})});let j={};try{j=await r.json()}catch{}if(!r.ok||j.error){toastMsg(j.error==='smb_track_not_available'?'Cette piste n’est pas encore disponible dans le catalogue SMB. Le scan continue en arrière-plan.':(j.message||j.error||'Lecture impossible'));return}if(j.preparing&&!j.gapless){toastMsg(j.engine==='virtuoso'?'Préparation USB native…':(j.already_running?'Préparation SMB déjà en cours…':'Préparation de la piste SMB… un seul clic suffit.'));let ps=document.getElementById('pstate');if(ps)ps.textContent='PRÉPARATION SMB…'}if(albumInfo&&(albumInfo.mode||'normal')==='gapless'&&j.cached)gaplessCacheNoticeUntil=Date.now()+8000;else gaplessCacheNoticeUntil=0;update()}
async function prev(){let r=await fetch('/api/nav',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({delta:-1})});if(!r.ok){let j=await r.json().catch(()=>({}));toastMsg(j.error||'Piste précédente indisponible');return}update()}
async function nextTrack(){let s=await(await fetch('/api/state')).json();if(!s.next_ready&&!s.external_renderer){toastMsg('Préparation de la piste suivante…');return}let r=await fetch('/api/nav',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({delta:1})});if(!r.ok){let j=await r.json().catch(()=>({}));toastMsg(j.error||'Piste suivante indisponible');return}update()}
async function playpause(){
    let s=lastState||await(await fetch('/api/state',{cache:'no-store'})).json();
    let browsingAlbum=(view==='album'&&albumInfo);
    let sameAlbum=!!(s.active&&browsingAlbum&&s.album_id&&s.album_id===albumInfo.album_id);
    if(!s.external_renderer&&browsingAlbum&&(!s.active||!sameAlbum)){await start(0);return}
    try{let r=await fetch('/api/playpause',{method:'POST'});if(!r.ok){let j=await r.json().catch(()=>({}));toastMsg(j.error||'Commande Play/Pause refusée par le Renderer');return}await update()}catch(e){toastMsg('Renderer indisponible : Play/Pause non transmis')}
}
async function seekFromMiniPlayer(ev){
 let s=lastState;
 if(!virt14Active(s)||!Number(s.duration)||!ev.currentTarget||ev.currentTarget.id!=='miniSeek')return;
 if(s.audio_output!=='renderer'&&(s.audio_engine==='virtuoso'||s.usb_native)){toastMsg('Seek indisponible en BitPerfect');return}
 if(seekGaplessActive(s)){toastMsg('Seek ou Gapless ? Il faut choisir…');return}
 if(seekBusy)return;
 let b=ev.currentTarget;
 let r=b.getBoundingClientRect();
 let ratio=Math.max(0,Math.min(1,(ev.clientX-r.left)/Math.max(1,r.width)));
 let seconds=ratio*Number(s.duration);
 seekBusy=true;let sp=seekSpinnerOn(b,ev.clientX,ev.clientY);
 try{
  let resp=await fetch('/api/seek',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({seconds})});
  if(!resp.ok){let j={};try{j=await resp.json()}catch{}toastMsg(j.error||'Déplacement impossible sur ce renderer');return}
  let mp=document.getElementById('miniProgress');if(mp)mp.style.width=(ratio*100)+'%';let me=document.getElementById('miniElapsed'),mr=document.getElementById('miniRemaining');if(me)me.textContent='−'+fmtTime(Math.max(0,Number(s.duration)-seconds));if(mr)mr.textContent=fmtTime(Number(s.duration));let mt=document.getElementById('miniDuration');if(mt)mt.textContent=fmtTime(seconds);
  await waitSeekResume(seconds);
 }catch(e){toastMsg('Déplacement impossible')}
 finally{seekSpinnerOff(b,sp);seekBusy=false;update()}
}
async function miniPlayPause(){
    let s=lastState||await(await fetch('/api/state',{cache:'no-store'})).json();
    if(!virt14Active(s)&&!virt14HasLoaded(s))return;
    await fetch('/api/playpause',{method:'POST'});setTimeout(update,150)
}
let virt14ReceivedQueue=null;
async function showRendererQueue(){
    if(!virt14Active(lastState)||virt14Direction(lastState)!=='incoming'){toastMsg('File Renderer locale indisponible');return}
    const gen=++virtPresentationGeneration;let response;
    try{response=await fetch('/api/renderer-local-queue',{cache:'no-store'})}catch(e){toastMsg('File Renderer indisponible');return}
    if(!response.ok){toastMsg('Impossible de lire la file du Renderer');return}
    let queue;try{queue=await response.json()}catch(e){toastMsg('File Renderer indisponible');return}
    if(gen!==virtPresentationGeneration||virt14Direction(lastState)!=='incoming'||!virt14Active(lastState))return;
    if(!queue.active){toastMsg('Aucune file Renderer active');return}
    const entries=queue.tracks||[];virt14ReceivedQueue=queue;
    const current=entries[virt14Index(queue.index,entries.length)]||{};
    const activeState=lastState&&lastState.external_renderer?lastState:{};
    // The now-playing artwork has already been resolved by the existing player.
    // Prefer it when queue entries have no usable albumArtURI.
    const art=activeState.art||current.art||'';
    const title=current.album||activeState.album||'Lecture distante';
    const artist=current.artist||activeState.artist||'Renderer Virtuoso';
    view='renderer-queue';navState('album');bottomnav.style.display='none';
    setMainViewClass('album');setHeaderBrand(artist);setHeaderAlbum(title);crumb.textContent='';
    const discGroups=[];
    let previousDisc=null;
    for(let i=0;i<entries.length;i++){
        const t=entries[i],disc=Math.max(1,Number(t.disc)||1);
        if(disc!==previousDisc){discGroups.push(`<div class="disc"><span>CD ${disc}</span></div>`);previousDisc=disc;}
        // Use exactly the same five grid cells as the standard album track rows.
        // A three-cell row makes CSS allocate the title a near-zero width.
        discGroups.push(`<div class="track fp-track ${i===queue.index?'fp-current':''}" data-renderer-jump="${i}" role="button" tabindex="0" title="Lire ce morceau"><div class="fp-eq" aria-hidden="true"><span></span><span></span><span></span></div><div class="num">${Number(t.track)||i+1}</div><div class="fp-track-title" title="${esc(t.title||'Piste '+(i+1))}">${esc(t.title||'Piste '+(i+1))}</div><div class="dur">${Number(t.duration)>0?fmtTime(t.duration):(i===queue.index&&Number(activeState.duration)>0?fmtTime(activeState.duration):'—')}</div><span class="track-add" aria-hidden="true"></span></div>`);
    }
    content.innerHTML=`<div class="player-layout renderer-album-layout"><section class="left"><div class="mode-row"><button class="btn" type="button" onclick="artists()" title="Revenir à la bibliothèque sans interrompre la lecture USB">← Bibliothèque</button><div class="mode-center"><span class="btn mode-choice on">Renderer Virtuoso</span></div></div><div class="cover-nav-row"><div class="cover-shell"><img id="rendererAlbumCover" class="cover" src="${esc(art)}" alt="Pochette de l’album"></div></div><div id="virt15QueueVolume" aria-label="Volume de lecture"></div><div id="virt15QueueTitle" class="virt15-live-title"></div><div id="virt15QueueTech" class="virt14-tracktech"></div></section><div class="divider"></div><section class="side"><div class="tabs"><span class="tab">${queue.complete?'File reçue':'Piste courante'} · ${entries.length} piste(s)</span><button class="tab" onclick="showRendererQueue()">Actualiser</button></div><div class="panel">${discGroups.join('')||'<div class="playlist-empty">Aucune piste</div>'}</div></section></div>`;
    document.getElementById("rendererQueueLayoutCSS")?.remove();
    content.insertAdjacentHTML("beforeend", '<style id="rendererQueueLayoutCSS">\n/* 0.864: Renderer — columns remain independent; album cover stays centred. */\nbody:not(.force-portrait) .renderer-album-layout{height:calc(100dvh - 160px)!important;max-height:calc(100dvh - 160px)!important;min-height:0!important;align-items:stretch!important;overflow:hidden!important}\nbody:not(.force-portrait) .renderer-album-layout>.left{height:100%!important;min-height:0!important;display:flex!important;flex-direction:column!important;overflow:hidden!important}\nbody:not(.force-portrait) .renderer-album-layout>.left .mode-row{flex:0 0 auto!important}\nbody:not(.force-portrait) .renderer-album-layout>.left .cover-nav-row{flex:1 1 auto!important;display:flex!important;align-items:center!important;justify-content:center!important;min-height:0!important;margin:0!important;padding:0!important}\nbody:not(.force-portrait) .renderer-album-layout>.left .cover-shell{flex:0 1 auto!important;float:none!important;margin:auto!important;align-self:center!important;width:min(100%,calc(100dvh - 300px))!important;max-width:100%!important;max-height:calc(100dvh - 300px)!important;aspect-ratio:1!important}\nbody:not(.force-portrait) .renderer-album-layout>.side{height:100%!important;min-height:0!important;display:flex!important;flex-direction:column!important;overflow:hidden!important}\nbody:not(.force-portrait) .renderer-album-layout>.side>.tabs{flex:0 0 auto!important}\nbody:not(.force-portrait) .renderer-album-layout>.side>.panel{flex:1 1 auto!important;min-height:0!important;overflow-y:auto!important;overscroll-behavior:contain;scrollbar-gutter:stable;padding-bottom:115px!important}\n</style>');
    const volume=document.getElementById('mpf3-volume'),volumeSlot=document.getElementById('virt15QueueVolume');if(volume&&volumeSlot)volumeSlot.appendChild(volume);
    const cover=document.getElementById('rendererAlbumCover');
    if(cover){
        cover.onerror=()=>{cover.onerror=null;if(activeState.art&&cover.src!==activeState.art)cover.src=activeState.art;};

    }
    setupPlayerPanelScroll();
    syncRendererQueueHighlight(activeState);virt14PlaceContextControls();virt14SyncContext(activeState);virt14RefreshCurrentView(activeState);
}

// 0.869: the native USB playback state, not a cached queue snapshot,
// owns the highlighted track. Keep it in sync without rebuilding the page.
function virt14ReceivedIndex(state,queue){
    if(!virt14Active(state)||virt14Direction(state)!=='incoming'||!queue||!Array.isArray(queue.tracks)||Number(state.count)!==queue.tracks.length)return -1;
    const i=virt14Index(state.index,queue.tracks.length);if(i<0)return -1;
    const t=queue.tracks[i];if(!virt14SameTitle(t.title,state.title))return -1;
    if(t.uri&&state.uri)return t.uri===state.uri?i:-1;
    if(queue.tracks.filter(x=>virt14SameTitle(x.title,state.title)).length!==1)return -1;
    return i;
}
function syncRendererQueueHighlight(state){
    if(view!=='renderer-queue'||!state)return;
    const index=virt14ReceivedIndex(state,virt14ReceivedQueue);
    const playing=state.transport==='PLAYING';
    content.querySelectorAll('[data-renderer-jump]').forEach(row=>{
        const active=Number(row.dataset.rendererJump)===index;
        row.classList.toggle('fp-current',active);
        row.classList.toggle('fp-paused',active&&!playing);
        row.setAttribute('aria-current',active?'true':'false');row.setAttribute('aria-disabled',index<0?'true':'false');
        const eq=row.querySelector('.fp-eq');
        if(eq)eq.style.visibility=active&&playing?'visible':'hidden';
    });
}
async function rendererJump(index){
    if(virt14ReceivedIndex(lastState,virt14ReceivedQueue)<0){toastMsg('File modifiée ou indisponible : actualiser la file reçue');return}
    const r=await fetch('/api/renderer-local-jump',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({index})}).catch(()=>null);
    if(!r||!r.ok){toastMsg('Impossible de lancer cette piste sur le Renderer');return;}
    await showRendererQueue();await update();
}
async function miniBarClick(){await returnToNowPlaying()}

async function stopit(){await fetch('/api/stop',{method:'POST'});update()}
async function purgePlaybackNow(){if(queuePurgeTimer){clearTimeout(queuePurgeTimer);queuePurgeTimer=null}queuePurgeArmedUntil=0;await fetch('/api/purge-playback',{method:'POST'});toastMsg('Lecture purgée — renderer libéré');lastState=null;await update()}
function paintQueueButtons(s){let armed=!!(s&&s.active&&Date.now()<queuePurgeArmedUntil);for(const id of ['playFromStart','mobileQueueBtn']){let b=document.getElementById(id);if(!b)continue;b.textContent=armed?'Stop & Purge':'File d’attente';b.classList.toggle('read-stop',armed);b.classList.toggle('read-ready',!armed);b.title=armed?'Arrêter et purger la lecture':'Afficher la file d’attente'}}
function armQueuePurge(){queuePurgeArmedUntil=Date.now()+6000;if(queuePurgeTimer)clearTimeout(queuePurgeTimer);paintQueueButtons(lastState||{});queuePurgeTimer=setTimeout(()=>{queuePurgeArmedUntil=0;queuePurgeTimer=null;paintQueueButtons(lastState||{})},6100)}
async function toggleReadPurge(){if(virtDiscographyActive&&virtDiscographyChosen){await virtDiscographyPlay(0);return}let s=lastState||await fetch('/api/state',{cache:'no-store'}).then(r=>r.json()).catch(()=>({}));let browsingAlbum=!!(view==='album'&&albumInfo);let sameAlbum=!!(s&&s.active&&browsingAlbum&&s.album_id&&s.album_id===albumInfo.album_id);if(!(s&&s.active)||(browsingAlbum&&!sameAlbum)){queuePurgeArmedUntil=0;await start(0);return}if(Date.now()<queuePurgeArmedUntil){await purgePlaybackNow();return}sideMode='playlist';renderSide();let p=document.getElementById('sidepanel');if(p)p.scrollTop=0;document.body.classList.remove('player-scroll-compact');setupPlayerPanelScroll();armQueuePurge()}

// 0.884: optional lyrics for the currently playing remote FLAC, independent of local source.
// Never queries third-party services, and never downloads lyrics on each 2 Hz state poll.
let remoteLyricsUri='',remoteLyricsOpen=false;
function syncRemoteLyricsAction(s){
    let btn=document.getElementById('remoteLyricsAction');
    let valid=virt14Active(s)&&virt14Direction(s)==='incoming';
    if(!valid){if(btn)btn.style.display='none';let pane=document.getElementById('remoteLyricsPane');if(pane)pane.style.display='none';remoteLyricsOpen=false;remoteLyricsUri='';return;}
    if(!btn){
       btn=document.createElement('button');btn.id='remoteLyricsAction';btn.textContent='Paroles distantes';
       btn.type='button';btn.style.cssText='position:fixed;right:18px;bottom:92px;z-index:120;background:#242933;color:#f5f5f5;border:1px solid #666;border-radius:12px;padding:9px 14px;cursor:pointer';
       btn.onclick=async()=>{
          let pane=document.getElementById('remoteLyricsPane');
          if(!pane){pane=document.createElement('div');pane.id='remoteLyricsPane';pane.style.cssText='position:fixed;inset:8% 9%;z-index:121;background:#17191e;color:white;overflow:auto;border:1px solid #666;border-radius:15px;padding:25px 22px;white-space:pre-wrap;line-height:1.55';document.body.appendChild(pane)}
          if(remoteLyricsOpen){pane.style.display='none';remoteLyricsOpen=false;return;}
          remoteLyricsOpen=true;pane.style.display='block';pane.textContent='Recherche des paroles dans les tags du fichier distant…';
          try{let r=await fetch('/api/lyrics/remote',{cache:'no-store'});let data=await r.json();if(!remoteLyricsOpen)return;
              pane.textContent=(data&&data.lyrics)?data.lyrics:((data&&data.status==='error')?'Lecture des paroles indisponible.':'Aucune parole locale accessible pour cette piste.');
          }catch(e){if(remoteLyricsOpen)pane.textContent='Impossible de lire les paroles distantes.'}
       };document.body.appendChild(btn);
    }
    btn.style.display='none';
    let key=[s.uri,s.title,s.artist,s.album,s.index].join('|');
    if(key!==remoteLyricsUri){remoteLyricsUri=key;remoteLyricsOpen=false;let pane=document.getElementById('remoteLyricsPane');if(pane)pane.style.display='none';}
}

/* Contextual controls, actual metadata and bounded title animation.
   Existing transport/popup functions are reused, never duplicated. */
function virt15LiveView(){return view==='album'||view==='playing-remote'||view==='renderer-queue'}
function virt15ArrangePlaybackControls(live){
 const strip=document.getElementById('miniplayer');if(!strip)return;
 const main=strip.querySelector('.virt14-main'),group=strip.querySelector('.minicontrols'),info=strip.querySelector('.minileft');
 const plus=document.getElementById('miniPlus'),stop=document.getElementById('virt14StopButton'),next=document.getElementById('miniNext'),holder=document.getElementById('virtPlayerActions');
 if(!main||!group||!info||!plus||!stop||!next||!holder)return;
 info.hidden=live;
 if(live){
  if(stop.parentElement!==group)group.insertBefore(stop,next);
  if(plus.parentElement!==group)group.appendChild(plus);
 }else{
  if(stop.parentElement!==holder)holder.appendChild(stop);
  if(plus.parentElement!==main)main.appendChild(plus);
 }
 strip.setAttribute('aria-label',live?'Commandes de lecture':'Mini-lecteur');
}
function virt14RestoreContextControls(){
 const holder=document.getElementById('virtPlayerActions');if(!holder)return;
 for(const id of ['castAudioButton','qualityAudioButton']){
  const node=document.getElementById(id);if(node&&node.parentElement!==holder)holder.appendChild(node);
 }
}
function virt14PlaceContextControls(){
 const holder=document.getElementById('virtPlayerActions');if(!holder)return;
 virt14RestoreContextControls();
 const cast=document.getElementById('castAudioButton'),quality=document.getElementById('qualityAudioButton');
 const album=document.getElementById('virt14AlbumButton'),lyrics=document.getElementById('virt14LyricsButton'),vu=document.getElementById('playerVisualToggle'),stop=document.getElementById('virt14StopButton');
 if(view==='album-preview'){
  const r=document.getElementById('virt14RenduSlot'),c=document.getElementById('virt14CastSlot');
  if(r&&quality)r.appendChild(quality);if(c&&cast)c.appendChild(cast);
 }else if(virt15LiveView()){
  holder.append(album,lyrics,vu,quality,cast);
 }else holder.append(album,cast,quality,lyrics,vu,stop);
 virt15ArrangePlaybackControls(virt15LiveView());
 virt14SyncContext(lastState);
}
function virt14SyncContext(s){
 const active=virt14Active(s),inbound=virt14Direction(s)==='incoming';
 const consult=view==='album-preview',live=view==='album'||view==='playing-remote'||view==='renderer-queue';
 const get=id=>document.getElementById(id);
 const hide=(id,hidden)=>{const e=get(id);if(e)e.hidden=hidden};
 hide('virt14AlbumTech',!consult);
 const info=virt14VerifiedPlaying(s,virtPlayingAlbum)?virtPlayingAlbum:(virt14VerifiedPlaying(s,albumInfo)?albumInfo:null);
 const album=get('virt14AlbumButton');
 if(album){
  album.hidden=consult||(!live&&!active);
  const label=live?(inbound?(view==='renderer-queue'?'Lecture':'File reçue'):(info?.album_id==='__mp3f_playlist__'?'Playlist':'Album')):'En cours';
  if(album.textContent!==label)album.textContent=label;
  album.disabled=!active||(live&&!inbound&&(!info||(!virt14CatalogAlbum(info.album_id)&&info.album_id!=='__mp3f_playlist__')));
  album.onclick=live&&view!=='renderer-queue'?()=>void virtOpenPlayingAlbum():()=>void returnToNowPlaying();
 }
 hide('castAudioButton',live||(consult&&get('castAudioButton')?.parentElement?.id!=='virt14CastSlot'));hide('qualityAudioButton',consult&&get('qualityAudioButton')?.parentElement?.id!=='virt14RenduSlot');
 hide('virt14StopButton',!consult&&!live);
 const stop=get('virt14StopButton');if(stop)stop.disabled=!active&&!(s&&s.transport==='TRANSITIONING')&&!(s&&s.gapless_prepare_state==='preparing')&&!(s&&s.smb_start_running);
 const lyrics=get('virt14LyricsButton');if(lyrics){
  lyrics.hidden=!live;lyrics.disabled=!active||(!inbound&&!(view==='album'&&info&&lyricsAvailable));
  lyrics.classList.toggle('on',inbound?remoteLyricsOpen:sideMode==='lyrics');
 }
 const vu=get('playerVisualToggle');if(vu){
  vu.hidden=!live;vu.disabled=view!=='album'||!info;vu.classList.toggle('on',playerVisualMode==='vu'&&view==='album');
 }
 if(consult)virt14PaintAlbumTech();
}
function virt14ToggleLyrics(){
 if(!virt14Active(lastState))return;
 if(virt14Direction(lastState)==='incoming'){
  const btn=document.getElementById('remoteLyricsAction');if(btn)btn.click();return;
 }
 if(view!=='album'||!virt14VerifiedPlaying(lastState,albumInfo)||!lyricsAvailable)return;
 if(document.body.classList.contains('virt9651-phone'))virt9651Switch('lyrics');
 else {if(playerVisualMode==='vu'){togglePlayerVisual()}virtToggleUnifiedLyrics()}
 virt14SyncContext(lastState);
}
function virt14ToggleVu(){
 if(view!=='album')return;
 if(document.body.classList.contains('virt9651-phone'))virt9651Switch('vu');
 else togglePlayerVisual();
 virt14SyncContext(lastState);
}
function virt14SetText(el,value){if(el&&el.textContent!==String(value??''))el.textContent=String(value??'')}
function virt14AlbumTechText(data){
 const ts=data?.loaded?.tracks||[];
 if(!ts.length)return 'Informations techniques indisponibles';
 const parts=[];
 const distinct=(field,format)=>{const values=ts.map(t=>t[field]).filter(v=>v!==undefined&&v!==null&&v!==''&&v!==0&&v!=='—'&&v!=='Audio');const unique=[...new Set(values.map(format))];if(unique.length&&values.length===ts.length)parts.push(unique.join(' / '))};
 distinct('codec',v=>String(v));distinct('bits',v=>v+' bits');distinct('sample_rate',v=>fmtRate(v));
 if(ts.every(t=>Number(t.duration)>0))parts.push(fmtTime(ts.reduce((sum,t)=>sum+Number(t.duration),0)));
 return parts.join(' · ')||'Informations techniques indisponibles';
}
function virt14PaintAlbumTech(){
 const el=document.getElementById('virt14AlbumTech');
 virt14SetText(el,virtPortraitAlbumData?.techText||'Informations techniques indisponibles');
}
function virt14ActivePreviewIndex(s,data){
 if(!data||!virt14Active(s)||!virt14CatalogAlbum(s.album_id)||String(s.album_id)!==data.id)return -1;
 const playing=virt14VerifiedPlaying(s,virtPlayingAlbum)?virtPlayingAlbum:null;
 if(playing){
  if(data.title&&playing.album&&!virt14SameTitle(data.title,playing.album))return -1;
  if(data.artist&&playing.artist&&!virt14SameTitle(data.artist,playing.artist))return -1;
  const t=playing.tracks[s.index];
  return virt14FindTrack(t,data.tracks);
 }
 // Without the actual queue projection, only accept unique compatible track
 // metadata; never assume the catalogue order equals the running queue order.
 if(!virt14VerifiedPlaying(s,data.loaded))return -1;
 const same=data.tracks.map((t,i)=>({t,i})).filter(({t})=>virt14SameTitle(t.title,s.title));
 if(same.length!==1)return -1;
 const a=Number(s.duration),b=Number(same[0].t.duration);
 return a>0&&b>0&&Math.abs(a-b)>2?-1:same[0].i;
}
function virt14PaintConsultation(s,scroll=false){
 if(view!=='album-preview'||!virtPortraitAlbumData)return;
 const idx=virt14ActivePreviewIndex(s,virtPortraitAlbumData),button=document.getElementById('virt14InProgress');
 if(button)button.hidden=!virt14Active(s)||idx>=0;
 let current=null;
 const list=content.querySelector('.virt965-tracks');
 if(!scroll&&list&&list.dataset.virt14Current===String(idx))return;
 if(list)list.dataset.virt14Current=String(idx);
 for(const row of content.querySelectorAll('[data-virt14-preview]')){
  const isCurrent=Number(row.dataset.virt14Preview)===idx&&idx>=0;
  row.classList.toggle('virt14-current',isCurrent);
  row.setAttribute('aria-current',isCurrent?'true':'false');
  row.querySelector('.virt14-see').hidden=!isCurrent;row.querySelector('.virt965-duration').hidden=isCurrent;
  if(isCurrent)current=row;
 }
 if(scroll&&current){requestAnimationFrame(()=>{
  if(!current.isConnected||view!=='album-preview'||current.getAttribute('aria-current')!=='true')return;
  const r=current.getBoundingClientRect(),nav=document.getElementById('virtUnifiedNav'),mini=document.getElementById('miniplayer');
  const top=nav?.getBoundingClientRect().bottom||0,bottom=mini?.getBoundingClientRect().top||window.innerHeight;
  if(r.top<top||r.bottom>bottom)current.scrollIntoView({block:'center',behavior:'auto'});
 })}
}
function virt14TrackTechText(s){return virt14Active(s)?[s.codec&&s.codec!=='Audio'?s.codec:'',Number.isFinite(Number(s.bits))&&Number(s.bits)>0?Number(s.bits)+' bits':'',Number.isFinite(Number(s.sample_rate))&&Number(s.sample_rate)>0?fmtRate(Number(s.sample_rate)):'',Number.isFinite(Number(s.bitrate))&&Number(s.bitrate)>0?Number(s.bitrate).toLocaleString('fr-FR')+' kb/s':''].filter(Boolean).join(' · '):''}
function virt14SetArt(img,url){
 if(!img)return;
 const value=String(url||'');
 if(img.dataset.virt14Url===value)return;
 img.dataset.virt14Url=value;img.hidden=true;
 if(!value){img.removeAttribute('src');return}
 img.onload=()=>{if(img.dataset.virt14Url===value)img.hidden=false};
 img.onerror=()=>{if(img.dataset.virt14Url===value)img.hidden=true};
 img.src=value;
}
function virt14PlayingArt(s){
 if(!virt14Active(s))return '';
 if(s.art)return s.art;
 const info=virt14VerifiedPlaying(s,virtPlayingAlbum)?virtPlayingAlbum:(virt14VerifiedPlaying(s,albumInfo)?albumInfo:null);
 return info?.art||'';
}
function virt15PlayingTitle(s){
 return virt14Active(s)?(s.title||'—'):(s&&(s.transport==='TRANSITIONING'||s.gapless_prepare_state==='preparing'||s.smb_start_running)?'Préparation…':'');
}
function virt14RefreshCurrentView(s){
 const title=virt15PlayingTitle(s),tech=virt14TrackTechText(s);
 for(const id of ['virt15TrackTitle','virt15QueueTitle','virt9651Track'])virt14SetText(document.getElementById(id),title);
 for(const id of ['virt14TrackTech','virt15QueueTech','virt9651Tech'])virt14SetText(document.getElementById(id),tech);
 if(view==='playing-remote'){
  const art=virt14Active(s)?s.artist:'',album=virt14Active(s)?s.album:'';
  const header=document.getElementById('brand'),headAlbum=document.getElementById('headAlbum');
  if(header&&header.textContent!==(art||'Virtuoso'))setHeaderBrand(art||'Virtuoso');
  if(headAlbum&&headAlbum.textContent!==(album||'Lecture en cours'))setHeaderAlbum(album||'Lecture en cours');
  virt14SetArt(document.getElementById('virt14RemoteCover'),virt14PlayingArt(s));
  virt14SetText(document.getElementById('virt14RemoteArtist'),virt14Active(s)?s.artist:'');
  virt14SetText(document.getElementById('virt14RemoteTitle'),title||'Aucune lecture en cours');
  virt14SetText(document.getElementById('virt14RemoteAlbum'),virt14Active(s)?s.album:'');
  virt14SetText(document.getElementById('virt14RemoteTech'),virt14TrackTechText(s));
 }
 // If the remote queue changes underneath the normal playing view, do not
 // continue showing stale album/lyrics. Reuse an honest current-track view.
 if(view==='album'&&virt14Active(s)&&!virt14VerifiedPlaying(s,albumInfo)&&!virt14ExplicitBusy&&s.transport!=='TRANSITIONING'){
  virt14RenderUnmatched(s);
 }
}
let virt14TitleTimer=null,virt14TitleAnimation=null,virt14TitleGeneration=0,virt14TitleKey='',virt14TitleWidth=-1;
const virt14ReducedMotion=window.matchMedia('(prefers-reduced-motion: reduce)');
function virt14CancelTitle(){
 ++virt14TitleGeneration;clearTimeout(virt14TitleTimer);virt14TitleTimer=null;
 if(virt14TitleAnimation){virt14TitleAnimation.cancel();virt14TitleAnimation=null}
}
function virt14ScheduleTitle(){
 virt14CancelTitle();
 const title=document.getElementById('minititle');
 if(!title||!title.isConnected||title.parentElement.clientWidth<=0||document.hidden||virt14ReducedMotion.matches||typeof title.animate!=='function')return;
 const gen=virt14TitleGeneration,overflow=Math.ceil(title.scrollWidth-title.parentElement.clientWidth);
 if(overflow<=1)return;
 const cycle=()=>{
  if(gen!==virt14TitleGeneration||document.hidden||virt14ReducedMotion.matches||!title.isConnected||title.parentElement.clientWidth<=0)return;
  const distance=Math.max(0,title.scrollWidth-title.parentElement.clientWidth);
  if(distance<=1)return;
  const duration=Math.max(1200,distance*24);
  virt14TitleAnimation=title.animate([{transform:'translateX(0)'},{transform:'translateX(-'+distance+'px)'}],{duration,easing:'ease-in-out',fill:'forwards'});
  virt14TitleAnimation.onfinish=()=>{
   if(gen!==virt14TitleGeneration)return;
   virt14TitleTimer=setTimeout(()=>{
    if(gen!==virt14TitleGeneration)return;
    const back=title.animate([{transform:'translateX(-'+distance+'px)'},{transform:'translateX(0)'}],{duration:Math.min(700,duration),easing:'ease-out'});
    virt14TitleAnimation.cancel();virt14TitleAnimation=back;
    back.onfinish=()=>{if(gen===virt14TitleGeneration)virt14TitleTimer=setTimeout(cycle,20000)};
   },600);
  };
 };
 virt14TitleTimer=setTimeout(cycle,3000);
}
function virt14RecheckTitle(){
 const title=document.getElementById('minititle'),width=title?.parentElement?.clientWidth??-1;
 if(width!==virt14TitleWidth){virt14TitleWidth=width;virt14ScheduleTitle()}
}
document.addEventListener('visibilitychange',()=>{if(document.hidden)virt14CancelTitle();else virt14ScheduleTitle()});
window.addEventListener('pagehide',virt14CancelTitle);
window.addEventListener('pageshow',virt14ScheduleTitle);
window.addEventListener('resize',virt14RecheckTitle);
if(virt14ReducedMotion.addEventListener)virt14ReducedMotion.addEventListener('change',virt14ScheduleTitle);
else if(virt14ReducedMotion.addListener)virt14ReducedMotion.addListener(virt14ScheduleTitle);
if(typeof ResizeObserver!=='undefined'){
 const title=document.getElementById('minititle');if(title)new ResizeObserver(virt14RecheckTitle).observe(title.parentElement);
}
function virt14PaintMini(s){
 const mini=document.getElementById('miniplayer');if(!mini)return;
 const active=virt14Active(s),preparing=s&&(s.transport==='TRANSITIONING'||s.gapless_prepare_state==='preparing'||s.smb_start_running),title=active?s.title||'—':preparing?'Préparation…':'—';
 mini.classList.toggle('mini-idle',!active);mini.classList.toggle('show',active);
 const titleEl=document.getElementById('minititle'),sub=document.getElementById('minisub');
 virt14SetText(titleEl,title);if(titleEl)titleEl.title=active?title:'';
 virt14SetText(sub,active?s.artist||'':'');
 virt14SetArt(document.getElementById('miniart'),virt14PlayingArt(s));
 const key=active?[s.album_id,s.index,s.uri,s.title,s.artist].join('|'):'';
 if(key!==virt14TitleKey){virt14TitleKey=key;virt14ScheduleTitle()}
 const duration=active&&Number(s.duration)>0?Number(s.duration):null,pos=active&&s.pos!==null&&s.pos!==undefined&&Number.isFinite(Number(s.pos))?Math.max(0,Number(s.pos)):null;
 const progress=document.getElementById('miniProgress');
 if(progress)progress.style.width=duration!==null&&pos!==null?(100*Math.min(1,pos/duration))+'%':'0%';
 virt14SetText(document.getElementById('miniRemaining'),duration!==null?fmtTime(duration):'—');
 virt14SetText(document.getElementById('miniDuration'),pos!==null?fmtTime(pos):'—');
 virt14SetText(document.getElementById('miniElapsed'),duration!==null&&pos!==null?'−'+fmtTime(Math.max(0,duration-pos)):'—');
 for(const id of ['miniPrev','miniNext','minipp']){
  const b=document.getElementById(id);if(!b)continue;b.disabled=!active&&!(id==='minipp'&&virt14HasLoaded(s));
  if(id==='minipp'){
   const name=active&&s.transport==='PLAYING'?'pause':'play';
   if(b.dataset.virt14Icon!==name){b.dataset.virt14Icon=name;b.innerHTML=fpIcon(name);b.setAttribute('aria-label',name==='pause'?'Pause':'Lecture')}
  }
 }
}

let virt14PollIssued=0,virt14PollApplied=0;
async function update(){const seq=++virt14PollIssued;let s;
 try{const response=await fetch('/api/state',{cache:'no-store'});if(!response.ok)throw Error('État indisponible');s=await response.json();}
 catch(e){if(seq>=virt14PollApplied){virt14PollApplied=seq;lastState=null;virt14PaintMini(null);virt14PaintConsultation(null);virt14SyncContext(null);virt14RefreshCurrentView(null);syncRendererQueueHighlight({})}return}
 if(seq<virt14PollApplied)return;virt14PollApplied=seq;try{
 // Only a new track can restore the live cover/queue, after ten idle seconds.
 const previous=lastState;
 if(virtDiscographyActive&&previous&&previous.active&&s&&s.active&&virtDiscographyLastAction&&Date.now()-virtDiscographyLastAction>=10000){
  const trackKey=x=>[String(x.album_id||''),String(x.index??''),String(x.title||'')].join('|');
  if(trackKey(previous)!==trackKey(s)){
   virtDiscographyClose();virtDiscographySetTop(false);
  }
 }
 lastState=s;virt9651Refresh(s);virtSyncPlusTech(s);virtPaintAlbumStates(s);syncRemoteLyricsAction(s);syncRendererQueueHighlight(s);syncAudioQualityButtons(s);updateVuTech(s);updatePlaylistPlaybackState(s);if(view==='playlist')paintPlaylistPlaybackState();syncPlaylistPlayerView(s);if(!(s&&s.active))queuePurgeArmedUntil=0;paintQueueButtons(s);renderPlaybackBasics(s);if(view==='album'&&virt14VerifiedPlaying(s,albumInfo)){let lk=albumInfo.album_id+'|playing|'+(Number(s.index)||0);if(lk!==lyricsAvailabilityKey)updateLyricsAvailability(true)}if(view==='album'&&sideMode==='lyrics'&&virt14VerifiedPlaying(s,albumInfo)&&(lyricsIndex!==Number(s.index)||lyricsAlbumId!==albumInfo.album_id)){lyricsIndex=-1;loadLyrics(true)}virt14PaintMini(s);virt14SyncContext(s);virt14PaintConsultation(s);virt14RefreshCurrentView(s);if(view!=='album'||!albumInfo||!document.getElementById('pstate'))return;let sameAlbum=!!(s.album_id&&albumInfo&&s.album_id===albumInfo.album_id);if(albumInfo&&s.active&&sameAlbum&&s.mode)albumInfo.mode=s.mode;renderPlaybackBasics(s);if(!sameAlbum){pstate.textContent=s.active?'AUTRE ALBUM EN LECTURE':'STOPPED';document.querySelectorAll('.fp-track').forEach(x=>x.classList.remove('fp-current','fp-past','fp-paused'));lastIndex=-1;return}pstate.textContent=s.transport==='PAUSED_PLAYBACK'?'PAUSED':(s.transport||'');updateTrackVisualState(s);lastIndex=s.active?s.index:-1}catch(e){console.error('FredPlayer UI update:',e)}}
setInterval(update,500);setInterval(loadQuickSources,15000);loadPrefs().then(async()=>{updateArtistGroupingChoice();await artists()});setTimeout(()=>{let s=document.getElementById('fpSplash');if(s)s.classList.add('hide')},1150);
</script></body></html>'''
HTML_UPNP=r'''<!doctype html><html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>MP3F - UPnP / DLNA</title><style>
:root{--bg:#0b0c0e;--panel:#121519;--panel2:#171a1f;--text:#eee;--muted:#a8adb3;--accent:#8b1e2d;--border:#30353b;--ok:#4ea46b}*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--text);font-family:system-ui,-apple-system,Segoe UI,Roboto,sans-serif}.wrap{max-width:980px;margin:auto;padding:24px}.head{display:flex;align-items:center;gap:12px;flex-wrap:wrap}.head h1{margin:0;font-size:1.55rem}.spacer{flex:1}.btn{border:1px solid var(--border);background:#1b1f24;color:var(--text);border-radius:10px;padding:10px 14px;cursor:pointer;font-weight:650}.btn.primary{background:var(--accent);border-color:var(--accent)}.btn:disabled{opacity:.55}.status{margin:18px 0;padding:12px 14px;background:var(--panel);border:1px solid var(--border);border-radius:12px;color:var(--muted)}.choices{display:grid;grid-template-columns:1fr 1fr;gap:12px;margin-bottom:18px}.choice{background:var(--panel);border:1px solid var(--border);border-radius:14px;padding:12px 14px}.choice .lab{font-size:.72rem;text-transform:uppercase;letter-spacing:.08em;color:var(--muted)}.choice .val{font-weight:800;margin-top:4px}.grid{display:grid;grid-template-columns:1fr 1fr;gap:18px}.section{background:var(--panel);border:1px solid var(--border);border-radius:16px;padding:15px}.section h2{font-size:.92rem;text-transform:uppercase;letter-spacing:.08em;margin:0 0 12px;color:var(--muted)}.device{display:grid;grid-template-columns:1fr auto;gap:6px 12px;padding:12px;margin:8px 0;border:1px solid var(--border);border-radius:12px;background:var(--panel2);cursor:pointer;transition:.12s ease}.device:hover{border-color:#666;transform:translateY(-1px)}.device.selected{border-color:var(--ok);box-shadow:0 0 0 1px var(--ok) inset}.name{font-weight:750}.kind{font-size:.72rem;color:var(--muted)}.meta{grid-column:1/-1;font-size:.82rem;color:var(--muted);overflow-wrap:anywhere}.pick{font-size:.76rem;color:var(--ok);font-weight:800}.empty{color:var(--muted);padding:8px 2px}.localbox{margin:0 0 12px;padding:13px;border:1px solid var(--border);border-radius:12px;background:#101319}.localbox.selected{border-color:var(--ok);box-shadow:0 0 0 1px var(--ok) inset}.localtitle{font-weight:800;margin-bottom:5px}.localcopy{font-size:.82rem;line-height:1.4;color:var(--muted);margin-bottom:10px}.localstatus{font-size:.78rem;color:var(--muted);margin-top:8px}.note{margin-top:16px;color:var(--muted);font-size:.82rem}@media(max-width:700px){.grid,.choices{grid-template-columns:1fr}}

/* Destination active : vert indépendant de la palette dynamique. */
#destinations .device.selected,#destinations #outAndroid.on{border:2px solid #28a65c!important;box-shadow:inset 0 0 0 1px #28a65c!important;background:#153b29!important;color:#f5fff8!important}
.lecture-nav{position:sticky;top:0;z-index:90;display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px;background:#101216;padding:12px;box-shadow:0 3px 12px #0008}.lecture-nav a{min-height:52px;display:flex;align-items:center;justify-content:center;text-align:center;border:1px solid #59636c;background:#252b31;color:#f5f5f5!important;text-decoration:none;border-radius:12px;font:650 14px/1.25 system-ui;padding:11px}.lecture-nav a:hover{border-color:#a89ac3}
body.mode-dlna #localSource,body.mode-dlna #smbSource,body.mode-dlna #destinations,body.mode-dlna .choices,body.mode-dlna .note{display:none!important}
body.mode-smb #localSource,body.mode-smb #servers,body.mode-smb #destinations,body.mode-smb .choices,body.mode-smb .note{display:none!important}
body.mode-renderer #localSource,body.mode-renderer #smbSource,body.mode-renderer #servers,body.mode-renderer .choices,body.mode-renderer .note{display:none!important}
body.mode-dlna .grid,body.mode-smb .grid,body.mode-renderer .grid{display:block}
body.mode-dlna .section,body.mode-smb .section,body.mode-renderer .section{margin-bottom:14px}
</style></head><body class="__MODE__"><nav class="lecture-nav"><a href="/">♫ Ma musique</a><a href="/settings">⚙ Les réglages</a><a href="/destination">◉ Choisir la destination</a><a href="/sources">▣ Choisir une autre source</a></nav><div class="wrap"><div class="head"><button class="btn" onclick="location.href='/'">Voir ma musique</button><h1 id="pageTitle">__HEADING__</h1><div class="spacer"></div><button id="scan" class="btn primary" onclick="rescan()">Rescanner</button></div><div id="status" class="status">Recherche des appareils UPnP/DLNA…</div><div class="choices"><div class="choice"><div class="lab">Source choisie</div><div id="chosenServer" class="val">—</div></div><div class="choice"><div class="lab">Sortie choisie</div><div id="chosenRenderer" class="val">—</div></div></div><div class="grid"><section class="section"><h2>Bibliothèques / Sources</h2><div id="localSource" class="localbox" onclick="activateLastLocal(event)" title="Cliquer pour reprendre la dernière bibliothèque locale"><div class="localtitle">Musique locale</div><div class="localcopy">Tu as de la musique sur cet appareil ou sur un disque connecté et tu veux la lire ? Choisis ici ta bibliothèque locale.</div><button class="btn" onclick="event.stopPropagation();pickLocal()">Ajouter / changer de dossier…</button><div id="localStatus" class="localstatus"></div><div id="localCatalogs" class="localstatus"></div></div><div id="smbSource" class="localbox" onclick="activateLastSmb(event)" title="Cliquer pour reprendre le dernier partage SMB"><div class="localtitle">Partage Samba / SMB</div><div class="localcopy">Ta musique est sur un PC ou un NAS du réseau local ? MP3F peut scanner directement un partage SMB.</div><div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;margin:7px 0"><button id="smbDiscoverBtn" class="btn" onclick="discoverSmb()">🔎 Scanner le réseau</button><span id="smbDiscoverStatus" class="localstatus" style="margin:0"></span></div><div id="smbDiscoverResults" style="display:none;margin:6px 0 10px;padding:8px;border:1px solid #343941;border-radius:10px"></div><input id="smbServer" class="btn" style="width:48%;margin:2px" placeholder="Serveur ou IP"><input id="smbShare" class="btn" style="width:48%;margin:2px" placeholder="Partage"><input id="smbFolder" class="btn" style="width:48%;margin:2px" placeholder="Sous-dossier (optionnel)"><input id="smbUser" class="btn" style="width:48%;margin:2px" placeholder="Utilisateur (optionnel)"><input id="smbPassword" class="btn" type="password" style="width:48%;margin:2px" placeholder="Mot de passe"><input id="smbDomain" class="btn" style="width:48%;margin:2px" placeholder="Domaine (optionnel)"><button class="btn" style="margin-top:6px" onclick="connectSmb()">Ajouter / scanner le partage SMB</button><div id="smbStatus" class="localstatus"></div></div><div id="servers"></div><div class="note" style="display:block!important"><a class="btn primary" href="/">Parcourir la bibliothèque sélectionnée</a></div></section><section class="section" id="destinations"><h2>Destination audio</h2><div class="localbox" style="margin-bottom:12px"><div class="localtitle">Lecture locale</div><button id="outAndroid" class="btn" onclick="chooseOutput('android')">Lecteur Android</button> <button class="btn" disabled title="Bit-perfect en développement">Lecture Bit-perfect · à venir</button><div class="localstatus">Android utilise le mixeur système : pas de garantie bit-perfect.</div></div><div class="localbox"><div class="localtitle">Lecture distante</div><div id="renderers"></div></div></section></div><div class="note">MP3F mémorise séparément la source musicale et la sortie audio sélectionnées.</div></div><script>
const esc=s=>String(s??'').replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));let last=null;
const did=d=>(d&&((d.udn||d.location)||''))||'';
function card(d,selected){let m=[d.manufacturer,d.model,d.ip].filter(Boolean).join(' · ');let id=encodeURIComponent(did(d));return `<div class="device ${selected?'selected':''}" onclick="pick('${d.kind}','${id}')"><div class="name">${esc(d.name||'Appareil UPnP')}</div><div class="kind">${selected?'<span class="pick">✓ CHOISI</span>':(d.kind==='server'?'SERVEUR':'RENDERER')}</div><div class="meta">${esc(m||d.location||'')}</div></div>`}
async function load(){let st=document.getElementById('status'),sb=document.getElementById('servers'),rb=document.getElementById('renderers');try{let r=await fetch('/api/upnp-devices',{cache:'no-store'}),d=await r.json();last=d;let n=(d.servers||[]).length+(d.renderers||[]).length;st.textContent=d.scanning?'Recherche en cours…':d.error?'Erreur : '+d.error:n?(n+' appareil(s)/rôle(s) détecté(s). Cliquez pour choisir.'):'Aucun appareil UPnP détecté.';let sid=did(d.selected_server),rid=did(d.selected_renderer);sb.innerHTML=(d.servers||[]).length?d.servers.map(x=>card(x,d.source_type!=='local'&&d.source_type!=='smb'&&did(x)===sid)).join(''):'<div class="empty">Aucun MediaServer détecté.</div>';document.getElementById('outAndroid').classList.toggle('on',d.audio_output==='android');document.getElementById('localCatalogs').innerHTML=(locCatalogHtml(d.local));rb.innerHTML=(d.renderers||[]).length?d.renderers.map(x=>card(x,d.audio_output!=='android'&&did(x)===rid)).join(''):'<div class="empty">Aucun MediaRenderer détecté.</div>';let loc=d.local||{},lb=document.getElementById('localSource'),ls=document.getElementById('localStatus');lb.classList.toggle('selected',d.source_type==='local');if(loc.scanning){ls.textContent='Analyse en cours… '+Number(loc.audio_seen||0).toLocaleString('fr-FR')+' fichier(s) audio détecté(s)'+(loc.current?' · '+loc.current:'');}else if(loc.error){ls.textContent='Erreur de scan : '+loc.error;}else if(loc.name){ls.textContent=(d.source_type==='local'?'✓ Source active · ':'Bibliothèque mémorisée · ')+loc.name+(loc.tracks?' · '+Number(loc.tracks).toLocaleString('fr-FR')+' piste(s)':'');}else{ls.textContent='Stockage interne, carte mémoire ou disque USB.';}let sm=d.smb||{},smb=document.getElementById('smbSource'),ss=document.getElementById('smbStatus');smb.classList.toggle('selected',d.source_type==='smb');if(sm.server&&!document.getElementById('smbServer').value){document.getElementById('smbServer').value=sm.server||'';document.getElementById('smbShare').value=sm.share||'';document.getElementById('smbFolder').value=sm.folder||'';document.getElementById('smbUser').value=sm.user||'';document.getElementById('smbDomain').value=sm.domain||'';document.getElementById('smbPassword').placeholder=sm.guest?'Mode Guest — aucun mot de passe':(sm.has_password?'Mot de passe enregistré — laisser vide pour le conserver':'Mot de passe');}if(sm.scanning){ss.textContent='Analyse SMB en cours… '+Number(sm.audio_seen||0).toLocaleString('fr-FR')+' piste(s)'+(sm.current?' · '+sm.current:'');}else if(sm.error){ss.textContent='Erreur SMB : '+sm.error;}else if(sm.name){ss.textContent=(d.source_type==='smb'?'✓ Source active · ':'Partage mémorisé · ')+sm.name+(sm.tracks?' · '+Number(sm.tracks).toLocaleString('fr-FR')+' piste(s)':'');}else{ss.textContent='SMB2/SMB3 recommandé.';}document.getElementById('chosenServer').textContent=d.source_type==='local'?(loc.name||'Bibliothèque locale'):(d.source_type==='smb'?(sm.name||((sm.server||'')+'/'+(sm.share||''))):(d.selected_server?(d.selected_server.name+' · '+(d.selected_server.ip||'')):'Aucune'));document.getElementById('chosenRenderer').textContent=d.audio_output==='android'?'Cet appareil · Android':d.selected_renderer?(d.selected_renderer.name+' · '+(d.selected_renderer.ip||'')):'Aucune'}catch(e){st.textContent='Impossible de lire les sources audio.'}}
function locCatalogHtml(loc){return (loc&&loc.libraries||[]).map((x,i)=>`<div style="display:flex;gap:8px;align-items:center;margin:7px 0"><button class="btn ${x.active?'on':''}" onclick="event.stopPropagation();activateLocalUri(${i})">${x.active?'✓ ':''}${esc(x.name)}</button><small style="opacity:.6">Catalogue ${i+1}</small></div>`).join('')}
async function activateLocalUri(i){let l=(last?.local?.libraries||[])[i];if(!l)return;let r=await fetch('/api/local-select',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({uri:l.uri})});if(!r.ok){document.getElementById('localStatus').textContent='Sélection impossible';return}await load()}
async function chooseOutput(output){let r=await fetch('/api/audio-output',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({output})});if(!r.ok){document.getElementById('status').textContent='Sortie audio non disponible';return}await load()}
async function pick(kind,id){let ident=decodeURIComponent(id);let r=await fetch('/api/upnp-select',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({kind,ident})});if(!r.ok){document.getElementById('status').textContent='Impossible de mémoriser cette sélection.';return}await load()}
async function activateLastLocal(ev){
 if(ev&&ev.target&&ev.target.closest('button,input'))return;
 let loc=(last&&last.local)||{};
 if(!loc.uri){pickLocal();return}
 let ls=document.getElementById('localStatus');ls.textContent='Retour à '+(loc.name||'la dernière bibliothèque locale')+'…';
 let r=await fetch('/api/source-reactivate',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({type:'local'})});let d={};try{d=await r.json()}catch{}
 if(!r.ok){ls.textContent='Impossible de reprendre la bibliothèque locale : '+(d.error||'source indisponible');return}
 await load();
}
async function activateLastSmb(ev){
 if(ev&&ev.target&&ev.target.closest('button,input'))return;
 let sm=(last&&last.smb)||{};
 if(!sm.server||!sm.share){document.getElementById('smbStatus').textContent='Aucun partage SMB mémorisé. Configure-le ci-dessous.';return}
 let ss=document.getElementById('smbStatus');ss.textContent='Retour à '+(sm.name||((sm.server||'')+'/'+(sm.share||'')))+'…';
 let r=await fetch('/api/source-reactivate',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({type:'smb'})});let d={};try{d=await r.json()}catch{}
 if(!r.ok){ss.textContent='Impossible de reprendre le partage SMB : '+(d.error||'source indisponible');return}
 await load();
}
function pickLocal(){if(window.AndroidLocal&&AndroidLocal.chooseLibrary){document.getElementById('localStatus').textContent='Choisis le dossier qui contient ta musique…';AndroidLocal.chooseLibrary();}else{document.getElementById('localStatus').textContent='Le sélecteur de dossiers est disponible dans l’application Android.';}}
function escSmb(x){return String(x??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]))}
function chooseSmbHost(ip){document.getElementById('smbServer').value=ip||'';document.getElementById('smbShare').focus()}
function chooseSmbShare(ip,share){document.getElementById('smbServer').value=ip||'';document.getElementById('smbShare').value=share||'';document.getElementById('smbFolder').focus()}
function drawSmbDiscovery(d){let box=document.getElementById('smbDiscoverResults'),st=document.getElementById('smbDiscoverStatus'),btn=document.getElementById('smbDiscoverBtn');btn.disabled=!!d.running;if(d.running){st.textContent='Recherche des serveurs SMB…';box.style.display='none';return}if(d.error){st.textContent='Découverte SMB : '+d.error}else{st.textContent=(d.hosts||[]).length?((d.hosts||[]).length+' serveur(s) SMB détecté(s)'):'Aucun serveur SMB détecté.'}let hs=d.hosts||[];if(!hs.length){box.style.display='none';box.innerHTML='';return}box.style.display='block';box.innerHTML=hs.map(h=>{let label=escSmb(h.name||h.ip),ip=escSmb(h.ip),sh=h.shares||[];let shares=sh.length?`<div style="display:flex;flex-wrap:wrap;gap:6px;margin-top:6px">${sh.map(x=>`<button class="btn" onclick='chooseSmbShare(${JSON.stringify(h.ip)},${JSON.stringify(x)})'>${escSmb(x)}</button>`).join('')}</div>`:`<div style="opacity:.62;font-size:.78rem;margin-top:4px">Partages non énumérés — sélectionnez le serveur puis saisissez le partage.</div>`;return `<div style="padding:8px 4px;border-bottom:1px solid #2b3036"><button class="btn" onclick='chooseSmbHost(${JSON.stringify(h.ip)})'><strong>${label}</strong>${h.name?` <span style="opacity:.55">${ip}</span>`:''}</button>${shares}</div>`}).join('')}
async function pollSmbDiscovery(){for(let i=0;i<80;i++){let d=await fetch('/api/smb-discovery',{cache:'no-store'}).then(r=>r.json());drawSmbDiscovery(d);if(!d.running)return d;await new Promise(r=>setTimeout(r,350))}}
async function discoverSmb(){document.getElementById('smbDiscoverStatus').textContent='Recherche des serveurs SMB…';let r=await fetch('/api/smb-discover',{method:'POST',headers:{'Content-Type':'application/json'},body:'{}'});let d=await r.json();if(!r.ok){document.getElementById('smbDiscoverStatus').textContent='Erreur : '+(d.error||'scan impossible');return}drawSmbDiscovery(d);await pollSmbDiscovery()}
async function connectSmb(){let b={server:document.getElementById('smbServer').value,share:document.getElementById('smbShare').value,folder:document.getElementById('smbFolder').value,user:document.getElementById('smbUser').value,password:document.getElementById('smbPassword').value,domain:document.getElementById('smbDomain').value};document.getElementById('smbStatus').textContent='Connexion au partage SMB…';let r=await fetch('/api/smb-config',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(b)});let d=await r.json();if(!r.ok){document.getElementById('smbStatus').textContent='Erreur SMB : '+(d.error||'connexion impossible');return}document.getElementById('smbPassword').value='';await load()}
async function rescan(){let b=document.getElementById('scan');b.disabled=true;document.getElementById('status').textContent='Recherche des appareils UPnP/DLNA…';try{await fetch('/api/upnp-scan',{method:'POST'});await load()}finally{b.disabled=false}}
async function startupLoad(){await load();setInterval(load,900)}
startupLoad();
</script></body></html>'''
HTML_LECTURE=r'''<!doctype html><html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><style>*{box-sizing:border-box}body{margin:0;background:#101216;color:#f4f4f5;font:16px system-ui}.wrap{max-width:950px;margin:auto;padding:22px}h1{text-align:center}.cards{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:18px}.card{min-height:170px;display:flex;flex-direction:column;justify-content:center;text-align:center;padding:25px;border:1px solid #454950;border-radius:18px;background:#20252b;color:inherit;text-decoration:none}.card strong{font-size:1.4rem}.card span{font-size:.92rem;color:#c0c3c9;margin-top:10px}.one{display:grid;grid-template-columns:1fr;gap:14px}.one .card{min-height:110px}@media(max-width:540px){.cards{grid-template-columns:1fr}.card{min-height:120px}}</style></head><body><div class="wrap"><a href="/settings" style="color:#eee">← Réglages</a><h1>Lecture</h1><div class="cards"><a class="card" href="/sources"><strong>SOURCES</strong><span>Où se trouve ma musique ?</span></a><a class="card" href="/destination"><strong>RENDERER</strong><span>Où ma musique sera-t-elle jouée ?</span></a></div><p style="margin-top:25px;text-align:center"><a style="color:#c9ace7" href="/diagnostic#dac-usb">Tester mon DAC USB</a></p><p style="margin-top:12px;text-align:center"><a style="color:#c9ace7" href="/virtuoso-authorized">Renderer · Appareils autorisés</a></p></div></body></html>'''
HTML_VQ_AUTH=r'''<!doctype html><html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><style>body{background:#101216;color:#f5f5f5;font:16px system-ui;margin:0;padding:24px}.wrap{max-width:750px;margin:auto}a{color:#c9ace7}.device{padding:15px;border:1px solid #444a54;background:#20252b;border-radius:14px;margin:12px 0;display:flex;align-items:center;justify-content:space-between;gap:12px}button{padding:12px 16px;color:#fff;background:#733443;border:1px solid #985767;border-radius:10px;font-weight:700}.muted{opacity:.75}small{word-break:break-all}</style></head><body><div class="wrap"><p><a href="/lecture">← Retour à Lecture</a></p><h1>Renderer — Appareils autorisés</h1><p class="muted">Un nouvel appareil doit être accepté sur ce renderer lors de sa première connexion. La révocation prend effet immédiatement.</p><div id="devices">Chargement…</div></div><script>const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));async function load(){let r=await fetch('/api/vq-authorized');let x=await r.json();devices.innerHTML=x.devices.length?x.devices.map(d=>`<div class="device"><div><strong>${esc(d.name)}</strong><p><small>${esc(d.id)}</small></p></div><button data-id="${esc(d.id)}">Révoquer</button></div>`).join(''):'<p>Aucun appareil associé pour le moment.</p>';devices.querySelectorAll('button').forEach(b=>b.onclick=async()=>{if(!confirm('Révoquer cet appareil ?'))return;let r=await fetch('/api/vq-revoke',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({device_id:b.dataset.id})});if(!r.ok)alert('Révocation impossible');await load()})}load();</script></body></html>'''

HTML_SOURCES=r'''<!doctype html><html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><style>*{box-sizing:border-box}body{margin:0;background:#101216;color:#f4f4f5;font:16px system-ui}.wrap{max-width:950px;margin:auto;padding:22px}h1{text-align:center}.cards{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:18px}.card{min-height:170px;display:flex;flex-direction:column;justify-content:center;text-align:center;padding:25px;border:1px solid #454950;border-radius:18px;background:#20252b;color:inherit;text-decoration:none}.card strong{font-size:1.4rem}.card span{font-size:.92rem;color:#c0c3c9;margin-top:10px}.one{display:grid;grid-template-columns:1fr;gap:14px}.one .card{min-height:110px}@media(max-width:540px){.cards{grid-template-columns:1fr}.card{min-height:120px}}.lecture-nav{position:sticky;top:0;z-index:90;display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px;background:#101216;padding:12px;box-shadow:0 3px 12px #0008}.lecture-nav a{min-height:52px;display:flex;align-items:center;justify-content:center;text-align:center;border:1px solid #59636c;background:#252b31;color:#f5f5f5!important;text-decoration:none;border-radius:12px;font:650 14px/1.25 system-ui;padding:11px}.lecture-nav a:hover{border-color:#a89ac3}</style></head><body><nav class="lecture-nav"><a href="/">♫ Ma musique</a><a href="/settings">⚙ Les réglages</a><a href="/destination">◉ Choisir la destination</a><a href="/sources">▣ Choisir une autre source</a></nav><div class="wrap"><h1>Sources musicales</h1><div class="one"><a class="card" href="/sources/local"><strong>LOCAL</strong><span>Musique sur cet appareil et supports USB</span></a><a class="card" href="/sources/dlna"><strong>DLNA</strong><span>Serveurs multimédias disponibles</span></a><a class="card" href="/sources/smb"><strong>SMB</strong><span>Partages réseau</span></a></div></div></body></html>'''
HTML_LOCAL_SOURCES=r'''<!doctype html><html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Virtuoso — Local</title><style>*{box-sizing:border-box}body{background:#101216;color:#f5f5f5;font:16px system-ui;margin:0}.wrap{max-width:1000px;margin:auto;padding:18px}.btn{border:1px solid #48515b;background:#21262c;color:inherit;border-radius:9px;padding:10px 14px;cursor:pointer;text-decoration:none;display:inline-block}.btn.main{background:#6e365e}.head{display:flex;gap:16px;align-items:center;justify-content:space-between;flex-wrap:wrap}h1{font-size:1.5rem}.master,.row{border:1px solid #383f49;border-radius:12px;background:#191d22;padding:16px;margin:12px 0}.master{display:flex;justify-content:space-between;align-items:center;gap:12px}.row{display:grid;grid-template-columns:minmax(0,1fr) 85px 160px 38px;align-items:center;gap:10px}.name{font-weight:700;overflow-wrap:anywhere}.path,.muted{color:#aab1bb;font-size:.82rem;overflow-wrap:anywhere}.check{text-align:center}.check label{display:block;font-size:.8rem;margin-bottom:9px}input[type=checkbox]{width:23px;height:23px;accent-color:#b981ff}.trash{border:0;background:none;color:#e3b3b3;font-size:1.25rem;cursor:pointer}.actions{margin:20px 0}.state{color:#c6bacf;font-size:.88rem}.empty{color:#adb4bd;padding:20px}@media(max-width:550px){.row{grid-template-columns:minmax(0,1fr) 62px 94px 30px;gap:5px;padding:10px}.check label{font-size:.65rem}.path{font-size:.69rem}}
.lecture-nav{position:sticky;top:0;z-index:90;display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px;background:#101216;padding:12px;box-shadow:0 3px 12px #0008}.lecture-nav a{min-height:52px;display:flex;align-items:center;justify-content:center;text-align:center;border:1px solid #59636c;background:#252b31;color:#f5f5f5!important;text-decoration:none;border-radius:12px;font:650 14px/1.25 system-ui;padding:11px}.lecture-nav a:hover{border-color:#a89ac3}</style></head><body><nav class="lecture-nav"><a href="/">♫ Ma musique</a><a href="/settings">⚙ Les réglages</a><a href="/destination">◉ Choisir la destination</a><a href="/sources">▣ Choisir une autre source</a></nav><div class="wrap"><div class="head"><a class="btn" href="/sources">← Sources</a><h1>Bibliothèques locales</h1></div><div class="master"><div><strong>Serveur UPnP — Afficher Virtuoso sur le réseau</strong><div class="muted">Interrupteur général. Désactiver conserve tous les choix individuels.</div></div><input id="master" type="checkbox" aria-label="Activer le serveur UPnP" onchange="changeServer(this.checked)"></div><div id="status" class="state"></div><div id="libs"></div><div class="actions" style="display:flex;flex-wrap:wrap;gap:10px"><button class="btn" onclick="pickLocal()">Choisir les dossiers</button><button class="btn main" onclick="activateListeningLibrary()">Sélectionner la bibliothèque locale</button></div><div id="listenStatus" class="state" role="status" aria-live="polite"></div><div class="muted">La corbeille oublie la bibliothèque dans Virtuoso. Les fichiers musicaux ne sont jamais supprimés.</div></div><script>const esc=s=>String(s??'').replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));let state={};async function post(path,body){const r=await fetch(path,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)}),d=await r.json();if(!r.ok)throw Error(d.error||'Erreur');return d}async function load(){state=await fetch('/api/local-sharing').then(r=>r.json());render()}function render(){master.checked=!!state.enabled;let ls=state.libraries||[];status.textContent=state.enabled?'Serveur réseau activé · '+ls.filter(x=>x.share).length+' bibliothèque(s) autorisée(s)':'Serveur réseau désactivé — préférences conservées';libs.innerHTML=ls.length?ls.map((x,i)=>`<div class="row"><div><div class="name">${esc(x.name)}</div><div class="path">${esc(x.uri)}</div></div><div class="check"><label>Afficher</label><input type="checkbox" ${x.show?'checked':''} onchange="changeLib(${i},'show',this.checked)"></div><div class="check"><label>Partager en réseau</label><input type="checkbox" ${x.share?'checked':''} onchange="changeLib(${i},'share',this.checked)"></div><button class="trash" title="Retirer cette bibliothèque" onclick="removeLib(${i})">🗑</button></div>`).join(''):'<div class="empty">Aucune bibliothèque enregistrée.</div>'}async function changeServer(v){try{state=await post('/api/local-server',{enabled:v});render()}catch(e){alert(e.message);load()}}async function changeLib(i,field,value){try{state=await post('/api/local-sharing',{uri:state.libraries[i].uri,field,value});render()}catch(e){alert(e.message);load()}}async function removeLib(i){let l=state.libraries[i];if(!confirm('Retirer « '+l.name+' » de Virtuoso ? Aucun fichier musical ne sera effacé.'))return;try{state=await post('/api/local-remove',{uri:l.uri});render()}catch(e){alert(e.message);load()}}async function activateListeningLibrary(){const ls=document.getElementById('listenStatus');ls.textContent='Activation de la bibliothèque locale…';try{const r=await fetch('/api/source-reactivate',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({type:'local'})});let d={};try{d=await r.json()}catch(e){}if(!r.ok){ls.textContent='Activation impossible : '+(d.error||'aucune bibliothèque locale mémorisée');return}ls.textContent='Bibliothèque locale sélectionnée. Tu peux revenir à ta musique.';await load()}catch(e){ls.textContent='Activation impossible : '+e.message}}function pickLocal(){if(window.AndroidLocal&&AndroidLocal.chooseLibrary){AndroidLocal.chooseLibrary();setTimeout(load,1500)}else alert('Sélecteur disponible uniquement dans l’application Android.')}setInterval(load,5000);load();</script></body></html>'''

HTML_SETTINGS=r'''<!doctype html><html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>MP3F — Réglages</title><style>
:root{color-scheme:dark;--bg:#0c0e11;--panel:#171a1f;--border:#343a43;--text:#f4f4f5;--muted:#a7abb2;--accent:#b981ff}
*{box-sizing:border-box}html,body{margin:0;min-height:100%;background:radial-gradient(circle at 50% -20%,#24202d 0,#101216 42%,var(--bg) 76%);color:var(--text);font-family:Inter,system-ui,-apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif}body{min-height:100vh}.wrap{width:min(1180px,calc(100% - 34px));min-height:100vh;margin:0 auto;padding:20px 0 24px;display:flex;flex-direction:column}.head{display:grid;grid-template-columns:1fr auto 1fr;align-items:center;gap:16px;margin-bottom:20px}.head-left{justify-self:start}.head h1{margin:0;text-align:center;font-size:clamp(1.45rem,2.4vw,2.15rem);letter-spacing:.16em;font-variant:small-caps;text-transform:uppercase}.btn{border:1px solid #3b4047;background:#17191d;color:#eee;border-radius:10px;padding:9px 13px;cursor:pointer}.btn:hover{background:#22262c}.grid{flex:1;display:grid;grid-template-columns:repeat(3,minmax(0,1fr));grid-template-rows:repeat(2,minmax(180px,1fr));gap:16px;align-content:center}.tile{position:relative;overflow:hidden;display:flex;flex-direction:column;justify-content:center;min-width:0;padding:24px 24px 22px;border:1px solid var(--border);border-radius:18px;background:linear-gradient(145deg,rgba(34,38,45,.96),rgba(20,23,28,.97));box-shadow:0 16px 40px #0005;text-decoration:none;color:inherit;cursor:pointer;transition:transform .16s ease,border-color .16s ease,background .16s ease}/* 056 revue : titres de toutes les tuiles au même niveau et centrés */
.grid .tile{justify-content:flex-start;align-items:stretch}
.grid .tile>.title{display:flex;align-items:center;justify-content:center;text-align:center;flex:0 0 3.1em;min-height:3.1em;margin:0 0 8px;padding:0 2px;line-height:1.22}
.grid .tile>.copy{flex:0 1 auto}
.tile:before{content:"";position:absolute;inset:0;background:radial-gradient(circle at 90% 0%,rgba(185,129,255,.12),transparent 36%);pointer-events:none}.tile:hover{transform:translateY(-3px);border-color:#626a76;background:linear-gradient(145deg,#282d35,#171a20)}.tile:active{transform:translateY(-1px)}.icon{font-size:2rem;line-height:1;margin-bottom:14px;filter:saturate(.9)}.title{font-size:clamp(1.12rem,1.8vw,1.42rem);font-weight:800;letter-spacing:.015em;margin-bottom:9px}.copy{font-size:clamp(.88rem,1.25vw,1rem);line-height:1.48;color:#d1d3d7}.arrow{position:absolute;right:18px;bottom:14px;font-size:1.2rem;opacity:.35}.footer{min-height:22px;margin-top:14px;text-align:center;font-size:.78rem;color:var(--muted);opacity:.72}.toast{position:fixed;left:50%;bottom:28px;transform:translate(-50%,16px);background:#11151a;border:1px solid #454c56;border-radius:12px;padding:11px 16px;box-shadow:0 15px 45px #0009;opacity:0;pointer-events:none;transition:.18s;z-index:20;max-width:min(90vw,620px);text-align:center}.toast.show{opacity:1;transform:translate(-50%,0)}
@media (orientation:portrait),(max-width:760px){.wrap{width:min(94%,760px);padding-top:14px}.head{margin-bottom:13px}.grid{grid-template-columns:repeat(2,minmax(0,1fr));grid-template-rows:repeat(3,minmax(0,1fr));gap:11px}.tile{padding:17px 16px 16px;border-radius:15px;min-height:0}.icon{font-size:1.6rem;margin-bottom:9px}.title{font-size:clamp(.98rem,3.4vw,1.2rem);margin-bottom:6px}.copy{font-size:clamp(.76rem,2.7vw,.92rem);line-height:1.38}.arrow{right:13px;bottom:10px}.footer{margin-top:9px}}
@media (max-width:480px){.wrap{width:96%}.grid{gap:8px}.tile{padding:14px 12px 13px}.copy{font-size:.76rem}.head h1{font-size:1.25rem}.btn{padding:7px 9px;font-size:.78rem}}
</style></head><body><div class="wrap"><div class="head"><div class="head-left"><button class="btn" onclick="location.href='/'">← Retour à la musique</button></div><h1>Réglages</h1><div></div></div><main class="grid">
<a class="tile" href="/appearance"><div class="title">Apparence</div><div class="copy">Tu veux modifier les couleurs de ton lecteur pour qu'il reflète ta personnalité ? C'est par ici…</div><div class="arrow">›</div></a>
<a class="tile" href="/sources/local"><div class="title">Locale</div><div class="copy">Choisir les dossiers et sélectionner la bibliothèque locale pour écouter.</div><div class="arrow">›</div></a>
<a class="tile" href="/lecture"><div class="title">Lecture</div><div class="copy">Choisir où se trouve ma musique et où elle sera jouée.</div><div class="arrow">›</div></a>
<div class="tile" onclick="location.href='/filters'"><div class="title">Filtres</div><div class="copy">Tu ne sais pas quoi écouter ? Ce bouton peut t'aider à choisir !</div><div class="arrow">›</div></div>
<a class="tile" href="/library"><div class="title">Bibliothèque</div><div class="copy">Tu viens d'ajouter des pistes et tu ne les vois pas ? As-tu été patient ? Oui ? Alors clique ici…</div><div class="arrow">›</div></a>
<div class="tile" onclick="location.href='/diagnostic'"><div class="title">Diag & Dev / Autoriser le DAC USB</div><div class="copy"><strong>__VIRTUOSO_CURRENT_BUILD__</strong><br>Quelque chose tousse ? Ou tes mains sont trop propres ? Viens voir ce qui se passe sous le capot…</div><div class="arrow">›</div></div>
<div class="tile" onclick="location.href='/donate'"><div class="title">Soutenir MP3F</div><div class="copy">Toutes les fonctions sont gratuites. Le don ne débloque qu’un MAGNIFIQUE splash screen.</div><div class="arrow">›</div></div>
</main><div class="footer">MP3F — MelomaniaPlayer3F · Form, Fun & Function</div></div><div id="toast" class="toast"></div><script>let tt;function soon(txt){let t=document.getElementById('toast');t.textContent=txt;t.classList.add('show');clearTimeout(tt);tt=setTimeout(()=>t.classList.remove('show'),2700)}</script></body></html>'''

HTML_DONATE=r'''<!doctype html><html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>MP3F — Soutenir le projet</title><style>
:root{--bg:#0b0c0e;--panel:#15181c;--text:#f2f2f2;--muted:#a8adb3;--accent:#8b1e2d;--border:#30353b}*{box-sizing:border-box}body{margin:0;background:radial-gradient(circle at 50% -20%,#241923 0,#111318 42%,var(--bg) 78%);color:var(--text);font-family:system-ui,-apple-system,Segoe UI,Roboto,sans-serif}.wrap{max-width:820px;margin:auto;padding:24px}.head{display:grid;grid-template-columns:1fr auto 1fr;align-items:center;gap:12px;margin-bottom:22px}.head h1{margin:0;text-align:center;font-size:1.55rem;text-transform:uppercase;letter-spacing:.08em}.btn{display:inline-flex;align-items:center;justify-content:center;border:1px solid var(--border);background:#1b1f24;color:var(--text);border-radius:12px;padding:11px 15px;text-decoration:none;font-weight:800;cursor:pointer}.btn.primary{background:var(--accent);border-color:var(--accent);font-size:1.05rem;padding:13px 18px}.card{background:var(--panel);border:1px solid var(--border);border-radius:20px;padding:24px}.heart{font-size:2.2rem;text-align:center}.lead{font-size:1.14rem;line-height:1.55;font-weight:720;text-align:center;margin:10px auto 22px;max-width:680px}.copy{font-size:1rem;line-height:1.65;color:#d7d9dc}.copy p{margin:0 0 16px}.magnifique{font-weight:950;letter-spacing:.045em}.actions{text-align:center;margin:25px 0 8px}.paypal{font-size:.88rem;color:var(--muted);text-align:center;margin-top:9px}.animal{margin-top:24px;padding-top:18px;border-top:1px solid var(--border);text-align:center;font-weight:750}.bio{font-style:italic}.foot{text-align:center;color:var(--muted);font-size:.8rem;margin-top:17px}@media(max-width:650px){.wrap{padding:16px}.head{grid-template-columns:1fr}.head h1{grid-row:1}.head>div:first-child{grid-row:2;text-align:center}.card{padding:19px}.lead{font-size:1.04rem}}
</style></head><body><div class="wrap"><div class="head"><div><button class="btn" onclick="location.href='/settings'">← Retour aux réglages</button></div><h1>Soutenir MP3F</h1><div></div></div><div class="card"><div class="heart">💛</div><div class="lead">Toutes les fonctionnalités de MP3F sont accessibles gratuitement. Un don n’est nécessaire que pour débloquer un <span class="magnifique">MAGNIFIQUE</span> splash screen.</div><div class="copy"><p>Les dons servent simplement à financer l’acquisition de matériel supplémentaire pour poursuivre les tests, améliorer la compatibilité et faire évoluer MP3F vers une version <span class="bio">« Bio »</span>.</p><p>Le montant est libre. Il n’existe ni fonction Premium, ni limitation volontaire de l’application pour les utilisateurs qui ne donnent pas.</p></div><div class="actions"><a class="btn primary" href="https://paypal.me/cesiumpenguin">Faire un don via PayPal</a></div><div class="paypal">paypal.me/cesiumpenguin</div><div class="animal">Aucun animal n’a été blessé pendant le développement de MP3F.</div></div><div class="foot">MP3F Beta5.11 · APK_0.880 · MelomaniaPlayer3F — Form, Fun & Function</div></div></body></html>'''

HTML_DIAGNOSTIC=r'''<!doctype html><html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>MP3F — Diagnostic & Développement</title><style>
:root{--bg:#0b0c0e;--panel:#15181c;--text:#eee;--muted:#a8adb3;--accent:#8b1e2d;--border:#30353b}*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--text);font-family:system-ui,-apple-system,Segoe UI,Roboto,sans-serif}.wrap{max-width:1180px;margin:auto;padding:24px}.head{display:grid;grid-template-columns:1fr auto 1fr;gap:14px;align-items:center;margin-bottom:22px}.head-left{display:flex;gap:10px;flex-wrap:nowrap}.head-left .btn{white-space:nowrap;padding:9px 11px;font-size:.88rem}.head h1{margin:0;text-align:center;font-size:1.6rem;text-transform:uppercase;letter-spacing:.08em}.btn{border:1px solid var(--border);background:#1b1f24;color:var(--text);border-radius:10px;padding:10px 14px;cursor:pointer;font-weight:700}.btn.primary{background:var(--accent);border-color:var(--accent)}.grid{display:grid;grid-template-columns:minmax(330px,.78fr) minmax(0,1.22fr);gap:20px}.panel{background:var(--panel);border:1px solid var(--border);border-radius:18px;padding:18px}.grid>.panel:first-child{padding:16px 17px}.panel h2{margin:0 0 4px;font-size:1.22rem}.tagline{color:var(--muted);font-size:.86rem;margin-bottom:10px}.info{display:grid;grid-template-columns:minmax(145px,.8fr) 1.4fr;border:1px solid var(--border);border-radius:14px;overflow:hidden}.row{display:contents}.row>div{padding:7px 10px;border-bottom:1px solid var(--border)}.lab{color:var(--muted);background:#111419}.val{font-weight:700;overflow-wrap:anywhere}.copy{line-height:1.55;color:#d5d8dc}.support-title{font-size:1.5rem;font-weight:900}.support-sub{font-size:.82rem;color:var(--muted);font-style:italic;margin:2px 0 14px}.support-block{margin:12px 0;padding:13px 14px;background:#101317;border:1px solid var(--border);border-radius:13px}.support-block-title{font-weight:900;font-size:1rem;margin-bottom:8px}.support-block .copy{font-size:.88rem;line-height:1.5}.support-report-intro{margin:17px 0 2px;font-weight:800;color:#dfe2e6}.field{margin-top:14px}.field label{display:block;font-size:.78rem;color:var(--muted);text-transform:uppercase;letter-spacing:.06em;margin-bottom:6px}.field textarea{width:100%;min-height:82px;resize:vertical;border:1px solid var(--border);border-radius:12px;background:#101317;color:var(--text);padding:11px 12px;font:inherit}.actions{display:flex;gap:10px;flex-wrap:wrap;margin-top:16px}.status{margin-top:10px;min-height:1.2em;color:var(--muted);font-size:.85rem}.devbox{margin-top:10px;padding:10px 12px;background:#111419;border:1px dashed #3a4048;border-radius:12px;color:var(--muted);font-size:.82rem}.mono{font-family:ui-monospace,SFMono-Regular,Consolas,monospace}.one-line{white-space:nowrap;overflow:hidden;text-overflow:ellipsis;font-size:.82rem}@media(max-width:780px){.head{grid-template-columns:1fr}.head h1{grid-row:1}.head-left{grid-row:2;justify-content:center}.grid{grid-template-columns:1fr}.info{grid-template-columns:1fr}.row{display:block;border-bottom:1px solid var(--border)}.row>div{border-bottom:0}.lab{padding-bottom:2px!important}.val{padding-top:2px!important}}
</style></head><body><div class="wrap"><div class="head"><div class="head-left"><button class="btn" onclick="location.href='/'">← Retour à la musique</button><button class="btn" onclick="location.href='/settings'">↑ Retour aux réglages</button></div><div><h1>Diagnostic & Développement</h1><div style="text-align:center;margin-top:5px;font-weight:800;color:#d8dbe0">__VIRTUOSO_CURRENT_BUILD__</div></div><div></div></div><div class="grid"><section id="dac-usb" class="panel" style="grid-column:1/-1"><h2>Autoriser le DAC USB</h2><div class="tagline">Autorisation Android uniquement, sans réservation exclusive.</div>
<label for="usbDac">DAC USB : </label><select id="usbDac" style="max-width:100%;padding:8px;background:#23272d;color:white;border-radius:8px"></select>
<div style="display:flex;gap:9px;flex-wrap:wrap;align-items:center;margin:12px 0"><button class="btn primary" id="usbAuthorize" onclick="usbAuthorizeOnly()">Autoriser le DAC USB</button><button class="btn" id="usbRefreshDacs" onclick="usbRefreshAuthorization()">Actualiser les DAC</button></div>
<p id="usbAuthorizationStatus" role="status" aria-live="polite"></p>
<fieldset id="usbAdvanced" style="min-width:0;border:1px solid var(--border);border-radius:12px;padding:12px;margin:18px 0 0">
<legend style="font-weight:750">Diagnostic avancé USB natif</legend>
<div class="tagline">Essais techniques et son USB natif après confirmation.</div>
<p style="color:#edd6a9">La réservation peut interrompre le son Android. Après restitution, il peut être nécessaire de débrancher/rebrancher le DAC.</p>
<div style="display:flex;gap:9px;flex-wrap:wrap;align-items:center;margin:12px 0"><button class="btn" id="usbResetSession" onclick="usbResetSession()">Libérer la réservation USB</button><span id="usbResetStatus" role="status" style="font-size:.85rem;color:#d9dbdf">Libère la session Virtuoso, sans débrancher les disques. Le retour du son n’est pas garanti.</span></div>
<div id="guidedUsb" style="border:1px solid #40464d;padding:15px;border-radius:12px;margin:12px 0">
<div id="stageStart"><button class="btn primary" id="usbStart" onclick="usbStartWizard()">Lancer le diagnostic avancé</button></div>
<div id="stageContinue" style="display:none"><button class="btn primary" id="usbContinue" onclick="usbContinueWizard()">Continuer</button></div>
<div id="stageHear" style="display:none"><strong>As-tu entendu du son ?</strong><p><button class="btn primary" onclick="usbHeard(true)">Oui</button> <button class="btn" onclick="usbHeard(false)">Non</button></p></div>
<div id="stageFolder" style="display:none"><h3>Choisir des fichiers FLAC</h3><p id="usbAlbumStatus">Aucun dossier choisi</p><button class="btn" onclick="usbGuidedFolder(true)">Choisir un autre dossier</button> <button class="btn primary" onclick="usbGuidedFolder(false)">Utiliser le dossier mémorisé</button><p id="usbFolderNotice" class="tagline">L'autorisation est mémorisée par Android tant qu'elle reste valide.</p></div>
<div id="stageFiles" style="display:none"><h3>Fichiers du dossier</h3><label for="usbFilePick">Choisir un morceau :</label> <select id="usbFilePick" style="max-width:100%;padding:9px;background:#23272d;color:white" onchange="usbGuidedTrack()"></select><p id="usbSelectedFormat"></p><button class="btn primary" id="usbPlaySelected" onclick="usbGuidedPlay(false)">Lancer la lecture</button> <button class="btn" onclick="usbGuidedPlay(true)">Lire l'album</button></div>
<div id="stagePlaying" style="display:none"><strong id="usbPlayingLabel">Lecture USB en cours</strong><p><button class="btn" onclick="usbGuidedStop(false)">Arrêter la piste</button> <button class="btn" onclick="usbGuidedStop(true)">Arrêter l'album</button></p></div>
<div id="stageAgain" style="display:none"><strong>Écoute d'un autre échantillon de test ?</strong><p><button class="btn primary" onclick="usbGuidedAgain(true)">Oui</button> <button class="btn" onclick="usbGuidedAgain(false)">Non — libérer le DAC</button></p></div>
<div id="stageResult" style="display:none"><strong>Résultat du diagnostic</strong><p id="usbPlainResult"></p><details><summary>Tu veux en savoir plus ?</summary><pre id="usbTechnicalResult" style="white-space:pre-wrap;overflow-wrap:anywhere"></pre></details><p>Tu souhaites nous communiquer des données de débogage ?</p><button class="btn" onclick="usbCopyWizard()">Copier le rapport (partage volontaire)</button></div>
</div>
<div style="display:none" id="usbMusicStatus"></div>
<div id="usbSaved" style="margin:6px 0;color:#b5ddc1">Rapports : vérification de Music/Support…</div><div id="usbStep" role="status" aria-live="polite" style="margin:10px 0;color:#dfe4ef">Prêt. Le test attend ton lancement.</div>
<ol id="usbSteps" style="line-height:1.85;margin:8px 0"></ol>
<details><summary>Détails techniques / réponse complète</summary><pre id="usbLog" style="white-space:pre-wrap;overflow-wrap:anywhere;max-height:300px;overflow:auto;font-size:12px"></pre></details>
<p id="usbHint" style="color:#adc3d5"></p></fieldset></section><section class="panel"><h2>Infos techniques</h2><div class="tagline">Les choses utiles quand on soulève le capot.</div><div id="info" class="info"><div class="row"><div class="lab">Chargement</div><div class="val">Lecture des informations…</div></div></div><div class="devbox">Ces informations décrivent l’environnement de MP3F. Elles peuvent être copiées avec ton rapport sans avoir à les retaper.</div></section><section class="panel"><div class="support-title">On te supporte</div><div class="support-sub">Dans tous les sens du terme.</div><div class="support-block"><div class="support-block-title">Ta lecture s’arrête après une piste ?</div><div class="copy">As-tu vérifié que tu essayais bien de jouer plus d’une piste ?<br><br><strong>Oui ? Alors ce n’est pas normal…</strong><br><br>Commence par couper puis réactiver les accès réseau de la machine source et de la destination. Certains services réseau peuvent rester partiellement bloqués : ils acceptent le lancement d’une piste, mais ne transmettent plus correctement la suite.<br><br>Si cela ne fonctionne toujours pas… alors il va falloir faire appel à nous :-)</div></div><div class="support-block"><div class="support-block-title">La lecture s’arrête lorsque l’écran s’éteint ou lorsque l’application passe au second plan ?</div><div class="copy">Vérifie les réglages d’optimisation de la batterie. Android peut limiter MP3F en arrière-plan, notamment après une installation ou une réinstallation.<br><br>Autorise MP3F à fonctionner en arrière-plan ou sélectionne <strong>« Pas de restrictions »</strong> dans les réglages batterie de l’application.<br><br>Tu ne sais pas comment faire ? <strong>Do your homework… ou fais comme tous les étudiants et demande à ChatGPT !</strong></div></div><div class="support-report-intro">Toujours pas réglé ? Donne-nous quelques détails :</div><div class="field"><label for="symptom">Symptôme</label><textarea id="symptom" placeholder="Ex. : la piste suivante ne démarre pas…"></textarea></div><div class="field"><label for="steps">Ce que tu faisais</label><textarea id="steps" placeholder="Ex. : lecture Gapless, puis clic sur piste suivante…"></textarea></div><div class="field"><label for="expected">Ce que tu attendais</label><textarea id="expected" placeholder="Ex. : passage immédiat à la piste suivante…"></textarea></div><div class="actions"><button class="btn primary" onclick="copyReport()">Copier le rapport de diagnostic</button><button class="btn" onclick="copyTech()">Copier les infos techniques</button></div><div id="status" class="status"></div></section></div></div><script>
let D={};const esc=s=>String(s??'').replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
function rows(d){let items=[['Version MP3F',d.version],['Build',d.build],['Système',d.os],['Plateforme',d.platform],['Python',d.python],['Appareil / hôte',d.device],['Adresse locale',d.local_ip],['Source audio',d.source],['Sortie / renderer',d.renderer],['Adresse renderer',d.renderer_ip],['UPnP détecté',d.upnp],['Filtres définis',d.filters],['Bibliothèque',d.library]];return items.map(x=>{let one=(x[0]=='Système'||x[0]=='Plateforme')?' one-line':'';let v=esc(x[1]??'—');return `<div class="row"><div class="lab">${esc(x[0])}</div><div class="val${one}" title="${v}">${v}</div></div>`}).join('')}
function techText(){let x=D;return [`MP3F ${x.version||'—'}`,`Build : ${x.build||'—'}`,`Système : ${x.os||'—'}`,`Plateforme : ${x.platform||'—'}`,`Python : ${x.python||'—'}`,`Appareil / hôte : ${x.device||'—'}`,`Adresse locale : ${x.local_ip||'—'}`,`Source audio : ${x.source||'—'}`,`Sortie / renderer : ${x.renderer||'—'}`,`Adresse renderer : ${x.renderer_ip||'—'}`,`UPnP détecté : ${x.upnp||'—'}`,`Filtres définis : ${x.filters??'—'}`,`Bibliothèque : ${x.library||'—'}`].join('\n')}
async function clip(t,msg){try{await navigator.clipboard.writeText(t);status.textContent=msg}catch(e){let ta=document.createElement('textarea');ta.value=t;document.body.appendChild(ta);ta.select();document.execCommand('copy');ta.remove();status.textContent=msg}}
function copyTech(){clip(techText(),'Infos techniques copiées.')}
function copyReport(){let t=techText()+`\n\nSYMPTÔME\n${symptom.value.trim()||'—'}\n\nCE QUE JE FAISAIS\n${steps.value.trim()||'—'}\n\nCE QUE J’ATTENDAIS\n${expected.value.trim()||'—'}`;clip(t,'Rapport de diagnostic copié. Merci !')}
async function load(){try{D=await fetch('/api/diagnostic',{cache:'no-store'}).then(r=>r.json());info.innerHTML=rows(D)}catch(e){info.innerHTML='<div class="row"><div class="lab">Erreur</div><div class="val">Impossible de lire les informations techniques.</div></div>'}}load();

// Assistant USB 0.844 : les actions sensibles sont confirmées par l'utilisateur.
let usbReport=[],usbBusy=false,usbCancelled=false,usbPhase='idle',usbSelected='';
const usbEl=id=>document.getElementById(id);
function usbRecord(label,ok,data){usbReport.push({step:label,ok,data});usbEl('usbSteps').innerHTML=usbReport.map(x=>'<li>'+esc(x.ok===true?'✓ ':x.ok===false?'✕ ':'… ')+esc(x.step)+'</li>').join('');usbEl('usbLog').textContent=JSON.stringify(usbReport,null,2)}
function usbMessage(msg){usbEl('usbStep').textContent=msg}
function usbWait(ms){return new Promise(done=>setTimeout(done,ms))}
async function usbGet(path,signal){const resp=await fetch(path,{cache:'no-store',signal});const obj=await resp.json();if(!resp.ok||obj.ok===false)throw Error(obj.error||obj.message||'HTTP '+resp.status);return obj}
async function usbPost(path,body,signal){const resp=await fetch(path,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body||{}),signal});const obj=await resp.json();if(!resp.ok||obj.ok===false)throw Error(obj.error||obj.message||'HTTP '+resp.status);return obj}
function usbFail(where,error){usbPhase='error';usbRecord(where,false,{error:String(error)});usbSaveReport();usbMessage('Arrêt à « '+where+' » : '+String(error));usbPhase='error';usbEl('usbHint').textContent='Copie le rapport pour que nous puissions examiner cette erreur. La session réservée reste active jusqu’à « Arrêter et restituer ».'}
async function usbCheckPcm24(){const e=document.getElementById('pcm24Result');e.textContent='Vérification en cours…';try{const r=await fetch('/api/usb/pcm24-integrity',{cache:'no-store'});const d=await r.json();e.textContent=(d.ok?'Convertisseur : OK':'Convertisseur : ÉCHEC')+'\n'+JSON.stringify(d,null,2)+'\nBit-perfect réel : NON VÉRIFIÉ';}catch(err){e.textContent='Erreur : '+String(err)}}
async function usbResetSession(){
 if(usbPermissionBusy)return;
 const btn=usbEl('usbResetSession'),out=usbEl('usbResetStatus');
 if(!confirm('Arrêter les tests USB et libérer la réservation Virtuoso ? Cela ne débranche aucun disque. Android peut nécessiter une reconnexion du DAC pour retrouver le son.'))return;
 btn.disabled=true;out.textContent='Arrêt et libération en cours…';
 try{
   usbCancelled=true;
   for(const path of ['/api/usb/album-stop','/api/usb/wav-stop']){
     try{await usbPost(path,{})}catch(err){usbRecord('Arrêt audio '+path,false,{error:String(err)})}
   }
   const result=await usbPost('/api/usb/release',{});
   usbRecord('Libération manuelle USB',true,result);
   usbSaveReport();
   const check=await usbGet('/api/usb/devices');
   out.textContent=check.interface_claimed?'Attention : réservation toujours indiquée active !':'Réservation Virtuoso libérée. Sortie Android non vérifiée.';
   usbMessage(out.textContent);
   await usbInit();
 }catch(err){out.textContent='Échec de la libération : '+String(err);usbMessage(out.textContent)}
 finally{btn.disabled=false}
}
// The normal permission path has no claim/release, audio, clock or test steps.
let usbPermissionBusy=false;
function usbPermissionControls(busy){
 usbPermissionBusy=busy;
 for(const id of ['usbAuthorize','usbRefreshDacs','usbDac','usbAdvanced'])usbEl(id).disabled=busy;
}
async function usbPermissionRequest(path,body,limit=5000){
 const controller=new AbortController(),timer=setTimeout(()=>controller.abort(),Math.max(1,limit));
 try{return body===undefined?await usbGet(path,controller.signal):await usbPost(path,body,controller.signal)}
 finally{clearTimeout(timer)}
}
function usbRenderDacs(v,selected){
 const select=usbEl('usbDac');select.innerHTML='';
 for(const d of v.devices||[]){
  const opt=document.createElement('option');opt.value=d.device_name;
  opt.textContent=d.device_name+' — '+d.vendor_id+':'+d.product_id+(d.has_permission?' (autorisé)':' (autorisation requise)');select.append(opt);
 }
 if([...select.options].some(x=>x.value===selected))select.value=selected;
}
function usbAuthorizationNote(v){return v.interface_claimed?' Une réservation existe déjà ; elle reste inchangée.':''}
function usbPermissionAvailable(){return !usbPermissionBusy&&!usbBusy&&!usbEl('usbResetSession').disabled}
async function usbRefreshAuthorization(){
 if(!usbPermissionAvailable())return;
 usbPermissionControls(true);
 const out=usbEl('usbAuthorizationStatus');
 try{
  const v=await usbPermissionRequest('/api/usb/devices');
  usbRenderDacs(v,usbEl('usbDac').value);
  out.textContent=(usbEl('usbDac').value?'Sélectionne le DAC à autoriser.':'Aucun DAC USB détecté.')+usbAuthorizationNote(v);
 }catch(e){out.textContent='Impossible de lire les DAC : '+String(e)}
 finally{usbPermissionControls(false)}
}
async function usbAuthorizeOnly(){
 if(!usbPermissionAvailable())return;
 const selected=usbEl('usbDac').value,out=usbEl('usbAuthorizationStatus');
 if(!selected){out.textContent='Aucun DAC sélectionné. Actualise les DAC après connexion.';return}
 usbPermissionControls(true);
 try{
  let devices=await usbPermissionRequest('/api/usb/devices');
  let found=(devices.devices||[]).find(d=>d.device_name===selected);
  if(!found)throw Error('DAC déconnecté. Actualise les DAC.');
  if(!found.has_permission){
   out.textContent='Accepte la demande Android. Attente de l’autorisation (30 s maximum)…'+usbAuthorizationNote(devices);
   await usbPermissionRequest('/api/usb/request-permission',{device_name:selected});
   const deadline=Date.now()+30000;
   let accepted=false;
   for(let i=0;i<30&&Date.now()<deadline;i++){
    await usbWait(Math.min(1000,Math.max(1,deadline-Date.now())));
    devices=await usbPermissionRequest('/api/usb/devices',undefined,Math.min(5000,Math.max(1,deadline-Date.now())));
    found=(devices.devices||[]).find(d=>d.device_name===selected);
    if(!found)throw Error('DAC déconnecté pendant l’autorisation.');
    if(found.has_permission){accepted=true;break}
   }
   if(!accepted)throw Error('Autorisation USB non accordée (refus ou délai écoulé).');
  }
  usbRenderDacs(devices,selected);
  out.textContent='Autorisation USB accordée — aucune réservation effectuée par cette opération.'+usbAuthorizationNote(devices);
 }catch(e){out.textContent='Autorisation USB non confirmée : '+String(e)}
 finally{usbPermissionControls(false)}
}
async function usbInit(){try{const v=await usbGet('/api/usb/devices');usbRenderDacs(v,usbEl('usbDac').value);if(!usbEl('usbDac').value)usbMessage('Aucun DAC USB détecté. Branche un DAC, puis relance le diagnostic.')}catch(e){usbMessage('Impossible de lire les appareils : '+e)}}
async function usbStartWizard(){if(usbBusy||usbPermissionBusy||usbEl('usbResetSession').disabled)return;usbBusy=true;usbCancelled=false;usbReport=[];usbPhase='start';usbEl('usbContinue').textContent='Continuer';usbEl('usbSteps').innerHTML='';usbEl('usbContinue').style.display='none';usbEl('usbHint').textContent='';usbEl('usbStart').disabled=true;
try{
await usbInit();usbSelected=usbEl('usbDac').value;if(!usbSelected)throw Error('Aucun DAC sélectionné');
usbMessage('Étape 1 — Autorisation USB Android…');let devices=await usbGet('/api/usb/devices');let found=(devices.devices||[]).find(d=>d.device_name===usbSelected);if(!found)throw Error('DAC déconnecté');
if(!found.has_permission){await usbPost('/api/usb/request-permission',{device_name:usbSelected});usbMessage('Accepte la demande Android. Attente de l’autorisation (30 s maximum)…');let accepted=false;for(let i=0;i<30&&!usbCancelled;i++){await usbWait(1000);devices=await usbGet('/api/usb/devices');found=(devices.devices||[]).find(d=>d.device_name===usbSelected);if(found&&found.has_permission){accepted=true;break}}if(!accepted)throw Error('Autorisation USB non accordée ou délai écoulé')}
if(usbCancelled)return;usbRecord('Autorisation USB Android',true,{device_name:usbSelected});
usbMessage('Étape 2 — Réservation exclusive du DAC : confirmation nécessaire.');
if(!confirm('Réserver le DAC USB ? Cela peut interrompre le son Android et nécessiter une reconnexion après restitution. Un essai sonore ne sera réalisé que sur confirmation ultérieure.')){usbRecord('Réservation exclusive',null,{status:'refusée par utilisateur'});usbMessage('Diagnostic arrêté : réservation non autorisée.');usbSaveReport();return}
const session=await usbGet('/api/usb/devices');if(session.interface_claimed){if(session.device_name!==usbSelected)throw Error('Une session USB est encore réservée sur '+session.device_name+'. Utilise « Libérer la réservation USB » avant de sélectionner un autre DAC.');usbRecord('Réservation exclusive existante',true,session)}else{const claim=await usbPost('/api/usb/claim',{device_name:usbSelected});if(!claim.interface_claimed)throw Error('Réservation non confirmée');usbRecord('Réservation exclusive',true,claim)}
if(usbCancelled)return;usbMessage('Étape 3 — Analyse PCM et descripteurs UAC2…');const pcm=await usbGet('/api/usb/pcm-probe');usbRecord('Diagnostic PCM et descripteurs',true,{native_pcm_planner_loaded:pcm.native_pcm_planner_loaded,iso_urb_allocation:pcm.iso_urb_allocation,uac2_stream_readiness:pcm.uac2_stream_readiness});
if(usbCancelled)return;usbMessage('Étape 4 — Lecture GET_CUR / GET_RANGE sur la connexion réservée…');const clock=await usbGet('/api/usb/clock-session-probe');const entries=(clock.clock_frequency_probe||{}).clock_sources||[];const clockOk=entries.some(c=>c.interface_claimed&&(c.cur_status==='ok'||c.range_status==='ok'||c.range_status==='partial'));usbRecord('Horloge UAC2 sur session réservée',clockOk,clock);
if(!clockOk)throw Error('GET_CUR / GET_RANGE non concluants : copie le rapport pour analyse');
usbPhase='review';usbSaveReport();usbMessage('Étape 5 — Lecture d’horloge obtenue. Vérifie les fréquences relevées avant de conclure.');usbEl('usbHint').textContent='Consulte « Détails techniques », puis copie le rapport. Tu peux confirmer le réglage à 44,1 kHz ; il sera relu sur le DAC après SET_CUR. Aucun son n’est envoyé.';usbEl('usbContinue').style.display='inline-block';usbStage('stageContinue');
}catch(e){if(!usbCancelled)usbFail(usbPhase==='start'?'Autorisation / diagnostic USB':'Diagnostic USB',e)}finally{usbBusy=false;usbEl('usbStart').disabled=false}}
async function usbContinueWizard(){
if(usbPhase==='clock-verified'){
 usbEl('usbContinue').style.display='none';
 if(!confirm('Essai expérimental : envoyer un signal 440 Hz à faible niveau directement au DAC pendant environ une seconde ? Le résultat sonore n’est pas garanti et la sortie Android peut rester interrompue.'))return;
 usbMessage('Configuration AudioStreaming et tentative isochrone…');
 try{const resp=await fetch('/api/usb/tone-test-833',{method:'POST',headers:{'Content-Type':'application/json'},body:'{}'});const r=await resp.json();usbRecord('Test USB continu 440 Hz — 3 secondes',r.ok===true,r);usbSaveReport();if(!resp.ok||r.ok===false)throw Error(r.error||r.message||'Échec du transfert isochrone');usbPhase='tone-tested';usbStage('stageHear');usbMessage('Test de 3 secondes terminé. Le son était-il continu, sans coupure ni craquement ? Arrête et restitue le DAC, puis transmets le rapport.');usbEl('usbHint').textContent='Vérifie si les 3 secondes étaient audibles et sans coupure. Le rapport indique les URB, paquets et octets achevés.';usbSaveReport()}catch(e){usbFail('Premier test sonore USB natif',e)}
 return;
}
usbEl('usbContinue').style.display='none';
if(!confirm('Autoriser Virtuoso à régler l’horloge USB à 44,1 kHz ? Cette commande MODIFIE la fréquence du DAC réservé. Le son nécessitera une confirmation distincte.')){usbRecord('SET_CUR 44,1 kHz',null,{status:'refusé'});usbSaveReport();usbMessage('Horloge inchangée ; restitution possible.');return}
usbMessage('Étape 5 — Réglage réel de l’horloge à 44,1 kHz et contrôle GET_CUR…');
try {const result=await usbPost('/api/usb/clock-set-44100',{});usbRecord('SET_CUR 44,1 kHz et relecture',true,result);usbPhase='clock-verified';usbSaveReport();usbMessage('Horloge confirmée à 44,1 kHz. Tu peux tenter le signal USB natif expérimental ou restituer le DAC.');usbEl('usbHint').textContent='Essai facultatif : 440 Hz à faible niveau pendant environ 3 secondes. Arrêt automatique et rapport Music/Support.';usbEl('usbContinue').textContent='Tester le son USB';usbEl('usbContinue').style.display='inline-block'}
catch(e){usbFail('SET_CUR / GET_CUR 44,1 kHz',e)}
}
async function usbPickMusic(){try{let r=await usbPost('/api/usb/wav-select',{});usbEl('usbMusicStatus').textContent=r.message||'Sélection de fichier lancée';}catch(e){usbMessage('Sélection audio : '+e)}}
async function usbStopMusic(){try{await usbPost('/api/usb/wav-stop',{});usbMessage('Arrêt de la lecture demandé.');}catch(e){usbMessage('Arrêt impossible : '+e)}}
async function usbPlayMusic(){
 if(usbBusy){usbMessage('Diagnostic déjà en cours.');return}
 // Reuse the real retained Android USB session even after a page reload or a prior failed file.
 // Never trust the JavaScript phase alone: verify claim and the DAC's UAC2 clock.
 try {
   const sess=await usbGet('/api/usb/devices');
   if(!sess.interface_claimed || !sess.device_name) {usbMessage('DAC non réservé : lance le diagnostic une fois.');return}
   const clock=await usbGet('/api/usb/clock-session-probe');
   const sources=(clock.clock_frequency_probe||{}).clock_sources||[];
   const ready=sources.some(c=>c.interface_claimed && c.cur_status==='ok' && Number(c.current_rate_hz)===44100);
   if(!ready){usbMessage('Horloge non réglée à 44,1 kHz : relance le réglage USB avant la lecture.');return}
   usbSelected=sess.device_name;
   if(usbPhase!=='clock-verified' && usbPhase!=='tone-tested' && usbPhase!=='music-tested'){
      usbPhase='clock-verified';usbRecord('Session USB 44,1 kHz retrouvée',true,{device_name:sess.device_name,current_rate_hz:44100});
   }
 } catch(e){usbMessage('Impossible de confirmer la session USB : '+String(e));return}
 const status=await usbGet('/api/usb/wav-status');
 if(!status.selected){usbMessage('Choisis d’abord un fichier FLAC ou WAV.');return}
 if(!confirm('Lire le morceau « '+status.name+' » sur le DAC USB réservé ? Le volume est atténué de 12 dB et la sortie Android peut être interrompue.'))return;
 usbMessage('Lecture USB en cours : '+status.name+' …');usbEl('usbMusicStatus').textContent='Lecture en cours';
 try{const result=await usbPost('/api/usb/wav-play',{});usbRecord('Lecture musicale USB native — FLAC / WAV',result.ok===true,result);usbPhase='music-tested';usbSaveReport();usbMessage(result.ok?'Lecture terminée. As-tu entendu le morceau entier ?':'Lecture incomplète : voir le rapport.');usbEl('usbMusicStatus').textContent=result.ok?'Terminé':'Échec'}
 catch(e){usbRecord('Lecture musicale USB',false,{error:String(e)});usbSaveReport();usbMessage('Lecture échouée : '+String(e)+' — tu peux sélectionner un autre FLAC 44,1 kHz sans refaire le diagnostic.');usbEl('usbMusicStatus').textContent='Échec de lecture'}
}
async function usbPickAlbum(){try{const r=await usbPost('/api/usb/album-select',{});usbEl('usbAlbumStatus').textContent=r.message||'Sélectionne un dossier';}catch(e){usbMessage('Dossier : '+e)}}
let usbAlbumPoll=null;
async function usbUpdateAlbum(){
 try{const r=await usbGet('/api/usb/album-status');const picked=await usbGet('/api/usb/album-selection');
 usbEl('usbAlbumStatus').textContent=(picked.count||0)+' piste(s) · '+(r.running?'Lecture '+r.index+'/'+r.count+' : '+r.title:r.message||'Prêt');
 if(!r.running && usbAlbumPoll){clearInterval(usbAlbumPoll);usbAlbumPoll=null;
 usbRecord('Lecture album USB',r.message==='Album terminé',r);usbSaveReport();usbMessage(r.message);}
 }catch(e){usbMessage('Suivi album : '+e)}
}
async function usbPlayAlbum(){
 try{const picked=await usbGet('/api/usb/album-selection');if(!picked.count){usbMessage('Sélectionne d’abord un dossier contenant des FLAC 16/44,1.');return;}
 if(!confirm('Lire '+picked.count+' piste(s) en ordre alphabétique, sur le DAC réservé à 44,1 kHz ?'))return;
 const r=await usbPost('/api/usb/album-play',{});usbMessage(r.message||'Lecture album lancée');
 if(usbAlbumPoll)clearInterval(usbAlbumPoll);usbAlbumPoll=setInterval(usbUpdateAlbum,1500);usbUpdateAlbum();
 }catch(e){usbMessage('Album : '+e)}
}
async function usbPlayAlbum48(){
 try{const picked=await usbGet('/api/usb/album-selection');if(!picked.count){usbMessage('Choisis un dossier de FLAC 24/48.');return;}
 if(!confirm('Lire les '+picked.count+' FLAC 24/48 ? Horloge du DAC réglée à 48 kHz. Android peut fournir du PCM 16 bits : essai NON bit-perfect.'))return;
 const r=await usbPost('/api/usb/album-play-48000',{});usbMessage(r.message||'Lecture album 48 kHz lancée');
 if(usbAlbumPoll)clearInterval(usbAlbumPoll);usbAlbumPoll=setInterval(usbUpdateAlbum,1500);usbUpdateAlbum();
 }catch(e){usbMessage('Album 48 kHz : '+e)}
}
async function usbPlayAlbumPcm24(rate){
 usbMessage('Préparation PCM24 sans conversion 16 bits — '+rate+' Hz…');
 const r=await usbPost('/api/usb/album-play-pcm24-'+rate,{});
 usbMessage(r.message||r.error||'Commande PCM24 envoyée');
 if(r.ok && typeof usbPollAlbum==='function')usbPollAlbum();
}
async function usbPlayAlbumRate(rate){
 try{const picked=await usbGet('/api/usb/album-selection');if(!picked.count){usbMessage('Choisis d’abord un dossier de FLAC.');return;}
 if(!confirm('Lire '+picked.count+' FLAC à '+(rate/1000)+' kHz ? Format source décodé en PCM16 : NON bit-perfect. Les longues pistes peuvent dépasser la limite mémoire.'))return;
 const r=await usbPost('/api/usb/album-play-'+rate,{});usbMessage(r.message||'Lecture album '+rate+' Hz lancée');
 if(usbAlbumPoll)clearInterval(usbAlbumPoll);usbAlbumPoll=setInterval(usbUpdateAlbum,1500);usbUpdateAlbum();
 }catch(e){usbMessage('Album '+rate+' Hz : '+e)}
}
async function usbStopAlbum(){try{await usbPost('/api/usb/album-stop',{});usbMessage('Arrêt album demandé.');}catch(e){usbMessage('Arrêt album : '+e)}}
async function usbStopWizard(){await usbStopAlbum();await usbStopMusic();usbCancelled=true;usbEl('usbContinue').style.display='none';try{const r=await usbPost('/api/usb/release',{});usbRecord('Libération de la session USB',true,r);usbSaveReport();usbMessage('Connexion fermée. Si Android reste muet, débranche puis rebranche le DAC.')}catch(e){usbFail('Restitution USB',e)}}
function usbCopyWizard(){clip(usbReportText(),'Rapport USB copié.');usbMessage('Rapport USB copié dans le presse-papiers.')}
function usbReportText(){
 const clean=usbReport.map(x=>({step:x.step,ok:x.ok,detail:x.ok===false?'Voir les erreurs techniques sur le téléphone':'Résultat conservé localement'}));
 return JSON.stringify({app:'Virtuoso',version:'0.857',created_at:new Date().toISOString(),phase:usbPhase,steps:clean},null,2);
}
let usbSaveTimer=null;
function usbSaveReport(){usbEl('usbSaved').textContent='Rapport local uniquement : partage sur demande.'}
async function usbChooseSupport(){try{const r=await usbPost('/api/usb/report-folder',{});usbEl('usbSaved').textContent=r.message||'Sélectionne Music/Support dans Android, puis relance le diagnostic.'}catch(e){usbEl('usbSaved').textContent=String(e)}}
async function usbStorageStatus(){try{const r=await usbGet('/api/usb/report-status');usbEl('usbSaved').textContent=r.configured?'Dossier de rapports configuré : Music/Support':'Avant le premier diagnostic, choisis le dossier Music/Support.'}catch(e){usbEl('usbSaved').textContent=String(e)}}

// 0.849 guided UI: existing native/Android APIs remain unchanged.
const guidedStages=['stageStart','stageContinue','stageHear','stageFolder','stageFiles','stagePlaying','stageAgain','stageResult'];
let guidedFiles=[],guidedMode='album',guidedStopped=false;
function usbStage(stage){for(const id of guidedStages){const e=document.getElementById(id);if(e)e.style.display=id===stage?'block':'none';}}
async function usbHeard(yes){
 usbRecord('Son entendu par utilisateur',yes,{confirmation:yes?'oui':'non'});
 if(!yes){usbMessage('Son non entendu. Consulte le rapport avant de retenter.');usbStage('stageResult');usbResult('Le signal de test n’a pas été entendu. Le transport USB n’est pas confirmé.');return;}
 usbStage('stageFolder');await usbGuidedFolder(false);
}
async function usbGuidedFolder(force){
 try{
   if(force){await usbPost('/api/usb/album-select',{});usbEl('usbFolderNotice').textContent='Valide la sélection dans Android, puis appuie sur « Utiliser le dossier mémorisé ». ';return;}
   const selected=await usbGet('/api/usb/album-formats');
   if(!selected.count){usbEl('usbFolderNotice').textContent='Aucun fichier disponible : choisis un dossier. Le dossier autorisé sera mémorisé.';return;}
   guidedFiles=selected.files||[];
   const pick=usbEl('usbFilePick');pick.replaceChildren();
   guidedFiles.forEach((file,i)=>{const opt=document.createElement('option');opt.value=i;opt.textContent=file.name+' — '+(file.bits||'?')+' bits / '+(file.rate_hz?file.rate_hz/1000:'?')+' kHz';pick.append(opt)});
   usbStage('stageFiles');usbGuidedTrack();
 }catch(e){usbEl('usbFolderNotice').textContent='Dossier inaccessible : '+String(e)+' — sélectionne-le à nouveau.';}
}
function usbGuidedTrack(){const file=guidedFiles[Number(usbEl('usbFilePick').value)];if(!file)return;
 const valid=(file.rate_hz===44100||file.rate_hz===48000||file.rate_hz===88200||file.rate_hz===96000||file.rate_hz===192000);
 usbEl('usbSelectedFormat').textContent='Fichier : '+(file.bits||'résolution inconnue')+' bits / '+(file.rate_hz?file.rate_hz/1000:'?')+' kHz'+(valid?'':' — fréquence non prise en charge par le test');
 usbEl('usbPlaySelected').disabled=!valid;
}
async function usbGuidedPlay(album){
 const first=guidedFiles[Number(usbEl('usbFilePick').value)];if(!first)return;
 // Current native album player selects the entire directory. Never fake a single-track start.
 if(!album){usbMessage('Le moteur actuel lit le dossier entier. Le lancement d’une piste isolée n’est pas encore disponible dans cet assistant.');return;}
 const rates=new Set(guidedFiles.map(f=>f.rate_hz));const bits=new Set(guidedFiles.map(f=>f.bits));
 if(rates.size!==1||bits.size!==1){usbMessage('Le moteur de test actuel exige un album de résolution homogène. Sélectionne un dossier homogène pour éviter toute conversion cachée.');return;}
 const rate=first.rate_hz;const pcm24=first.bits===24;
 let endpoint=pcm24&&[48000,88200,96000,192000].includes(rate)?'/api/usb/album-play-pcm24-'+rate:
   ({44100:'/api/usb/album-play',48000:'/api/usb/album-play-48000',88200:'/api/usb/album-play-88200',96000:'/api/usb/album-play-96000',192000:'/api/usb/album-play-192000'})[rate];
 if(!endpoint){usbMessage('Format non pris en charge par ce moteur de test.');return;}
 try{const start=await usbPost(endpoint,{});if(start&&start.ok===false)throw new Error(start.error||start.message||'Démarrage USB refusé');guidedMode='album';guidedStopped=false;usbStage('stagePlaying');usbEl('usbPlayingLabel').textContent='Lecture '+first.bits+' bits / '+rate/1000+' kHz (fichier source).';usbMessage('Lecture en cours. La conservation de la résolution reste à vérifier côté transport.');
 if(usbAlbumPoll)clearInterval(usbAlbumPoll);usbAlbumPoll=setInterval(usbGuidedPoll,1500);
 }catch(e){usbMessage('Échec de lecture : '+e);usbStage('stageResult');usbResult('La lecture USB a échoué.');}
}
async function usbGuidedPoll(){try{let s=await usbGet('/api/usb/album-status');if(!s.running&&!guidedStopped){guidedStopped=true;clearInterval(usbAlbumPoll);usbAlbumPoll=null;usbRecord('Lecture album',s.message==='Album terminé',s);usbStage('stageAgain');usbMessage(s.message||'Lecture terminée');if(s.message && /Échec|Erreur|error/i.test(s.message))usbResult('Lecture interrompue : '+s.message);}}catch(e){usbMessage('Suivi : '+e)}}
async function usbGuidedStop(album){guidedStopped=true;
 try{await usbPost('/api/usb/album-stop',{});if(usbAlbumPoll){clearInterval(usbAlbumPoll);usbAlbumPoll=null;}usbRecord(album?'Arrêt album':'Arrêt piste',true,{note:album?'Album arrêté':'Arrêt de la piste demandé : le moteur actuel interrompt également l’album'});usbStage('stageAgain');usbMessage(album?'Album arrêté, DAC conservé.':'Piste arrêtée ; ce moteur interrompt aussi l’album. DAC conservé.');}catch(e){usbMessage('Arrêt impossible : '+e)}
}
async function usbGuidedAgain(yes){if(yes){usbStage('stageFolder');usbEl('usbFolderNotice').textContent='Choisis un autre dossier, ou garde le dossier déjà mémorisé.';return;}
 try{await usbPost('/api/usb/release',{});usbRecord('DAC restitué à Android',true,{});usbResult('DAC libéré pour Android. La fidélité PCM24 de bout en bout reste non vérifiée.');usbStage('stageResult');}catch(e){usbResult('Libération du DAC non confirmée : '+e);usbStage('stageResult')}
}
function usbResult(message){usbEl('usbPlainResult').textContent=message;usbEl('usbTechnicalResult').textContent=usbReportText();}

usbStorageStatus();usbRefreshAuthorization();
</script></body></html>'''

HTML_LIBRARY=r'''<!doctype html><html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>MP3F — Bibliothèque</title><style>
:root{color-scheme:dark;--bg:#0b0c0e;--panel:#14171b;--text:#f3f3f3;--muted:#a1a7b0;--accent:#8b1e2d;--border:#30353b;--ok:#62b879}*{box-sizing:border-box}body{margin:0;background:radial-gradient(circle at 50% -25%,#211b25 0,#101216 42%,var(--bg) 76%);color:var(--text);font-family:system-ui,-apple-system,Segoe UI,Roboto,sans-serif}.wrap{max-width:1180px;margin:auto;padding:24px}.head{display:grid;grid-template-columns:1fr auto 1fr;align-items:center;gap:12px;margin-bottom:22px}.head-left{justify-self:start;display:flex;gap:8px;flex-wrap:wrap}.head h1{margin:0;font-size:1.55rem;text-align:center;text-transform:uppercase;letter-spacing:.12em;font-variant-caps:all-small-caps}.btn{border:1px solid var(--border);background:#1b1f24;color:#eee;border-radius:10px;padding:10px 14px;cursor:pointer;font-weight:750}.btn.primary{background:var(--accent);border-color:var(--accent)}.btn:disabled{opacity:.45}.source{text-align:center;color:var(--muted);margin:-10px 0 20px}.grid{display:grid;grid-template-columns:repeat(5,1fr);gap:12px;margin-bottom:18px}.stat,.panel{background:var(--panel);border:1px solid var(--border);border-radius:16px}.stat{padding:18px;text-align:center}.num{font-size:clamp(1.65rem,3vw,2.5rem);font-weight:850}.lab{font-size:.78rem;color:var(--muted);margin-top:5px}.layout{display:grid;grid-template-columns:1fr 1fr;gap:18px}.panel{padding:20px}.panel h2{margin:0 0 11px;font-size:1.08rem}.copy{line-height:1.58;color:#d3d6db}.dates{display:grid;gap:10px;margin-top:15px}.date{display:flex;justify-content:space-between;gap:18px;padding:11px 12px;background:#0f1216;border:1px solid #292e35;border-radius:11px;font-size:.86rem}.date span:first-child{color:var(--muted)}.warning{margin-top:16px;padding:13px 14px;border-radius:12px;background:#25191b;border:1px solid #5a3035;color:#edcdd1;line-height:1.45}.advice{margin:16px 0 13px;font-weight:800;text-align:center;font-size:1.05rem}.refreshbox{text-align:center}.status{margin-top:13px;color:var(--muted);font-size:.86rem;min-height:1.4em}.spin{display:inline-block;width:12px;height:12px;border:2px solid #ffffff32;border-top-color:var(--accent);border-radius:50%;animation:spin .8s linear infinite;vertical-align:-2px;margin-right:7px}@keyframes spin{to{transform:rotate(360deg)}}.done{color:var(--ok)}@media(max-width:900px){.grid{grid-template-columns:repeat(3,1fr)}.layout{grid-template-columns:1fr}}@media(max-width:620px){.wrap{padding:14px}.head{grid-template-columns:1fr}.head h1{grid-row:1}.head-left{grid-row:2}.grid{grid-template-columns:repeat(2,1fr)}}
</style></head><body><div class="wrap"><div class="head"><div class="head-left"><button class="btn" onclick="location.href='/'">← Retour à la musique</button><button class="btn" onclick="location.href='/settings'">↑ Retour aux réglages</button></div><h1>Bibliothèque</h1><div></div></div><div id="source" class="source">Lecture de la bibliothèque…</div><div class="grid"><div class="stat"><div id="albumartists" class="num">—</div><div class="lab">Artistes de l’album</div></div><div class="stat"><div id="artists" class="num">—</div><div class="lab">Artistes</div></div><div class="stat"><div id="albums" class="num">—</div><div class="lab">Albums</div></div><div class="stat"><div id="tracks" class="num">—</div><div class="lab">Pistes</div></div><div class="stat"><div id="genres" class="num">—</div><div class="lab">Genres</div></div></div><div class="layout"><section class="panel"><h2>État de la bibliothèque</h2><div class="copy">MP3F surveille automatiquement les changements de ta bibliothèque. Si tu viens d’ajouter des titres, ils devraient apparaître rapidement : compte généralement 30 secondes à 1 minute.</div><div class="dates"><div class="date"><span>Dernier rafraîchissement automatique</span><strong id="lastAuto">—</strong></div><div class="date"><span>Dernier rafraîchissement complet</span><strong id="lastFull">—</strong></div></div><div id="statStatus" class="status"><span class="spin"></span>Calcul des statistiques…</div></section><section class="panel"><h2>Forcer un rafraîchissement complet</h2><div class="copy">Si les titres ajoutés n’apparaissent toujours pas, tu peux forcer le rafraîchissement complet. Mais cela peut prendre du temps, et MP3F sera occupé à reconstruire la bibliothèque pendant l’opération.</div><div class="warning">À utiliser seulement si un peu de patience n’a pas suffi.</div><div id="advice" class="advice">Je regarde d’abord combien de musique tu as…</div><div class="refreshbox"><button id="refresh" class="btn primary" onclick="fullRefresh()">Sésame, rafraîchis-toi !</button><div id="refreshStatus" class="status"></div></div></section></div></div><script>
const fmt=n=>Number(n||0).toLocaleString('fr-FR');function when(ts){if(!ts)return 'Pas encore enregistré';let d=new Date(ts*1000);return d.toLocaleDateString('fr-FR')+' à '+d.toLocaleTimeString('fr-FR',{hour:'2-digit',minute:'2-digit'})}function advice(n){if(!n)return 'Le café peut attendre : je compte encore les pistes…';if(n<2500)return 'Va te préparer un café.';if(n<8000)return 'Tu as le temps de cuire un steak.';if(n<20000)return 'Un menu complet devrait faire l’affaire.';return 'Bonne nuit. On se revoit demain.'}function paint(d){['albumartists','artists','albums','tracks','genres'].forEach(k=>document.getElementById(k).textContent=fmt(d[k]));document.getElementById('advice').textContent=advice(d.tracks);document.getElementById('statStatus').innerHTML='<span class="done">✓ Statistiques à jour.</span>'}async function status(){try{let d=await fetch('/api/library-refresh-status',{cache:'no-store'}).then(r=>r.json());lastAuto.textContent=when(d.last_refresh);lastFull.textContent=when(d.last_full_refresh);if(d.stats_scanning){let p=d.stats_progress||{},txt=p.total?('Indexation : '+fmt(p.done)+' / '+fmt(p.total)+' albums…'):'Préparation de l’index…';statStatus.innerHTML='<span class="spin"></span>'+txt}}catch(e){}}async function loadStats(force=false){statStatus.innerHTML='<span class="spin"></span>Calcul des statistiques…';let timer=setInterval(status,700);try{let r=await fetch('/api/library-stats'+(force?'?force=1':''),{cache:'no-store'}),d=await r.json();if(r.ok)paint(d);else throw Error()}catch(e){statStatus.textContent='Impossible de calculer les statistiques.'}finally{clearInterval(timer);await status()}}async function fullRefresh(){refresh.disabled=true;refreshStatus.innerHTML='<span class="spin"></span>Récupération / indexation en cours…';try{let r=await fetch('/api/refresh-library',{method:'POST'});if(!r.ok)throw Error();await loadStats(true);refreshStatus.innerHTML='<span class="done">✓ Bibliothèque rafraîchie.</span>'}catch(e){refreshStatus.textContent='Impossible de rafraîchir la bibliothèque.'}finally{refresh.disabled=false;await status()}}async function init(){try{let s=await fetch('/api/library-source',{cache:'no-store'}).then(r=>r.json());source.textContent='Source : '+(s.name||'Bibliothèque')}catch(e){}await status();await loadStats(false)}init();
</script></body></html>'''

HTML_FILTERS=r'''<!doctype html><html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>MP3F - Filtres</title><style>
:root{color-scheme:dark;--bg:#0b0c0e;--panel:#121519;--panel2:#171a1f;--text:#f3f3f3;--muted:#9ca3ad;--accent:#8b1e2d;--border:#30353b;--ok:#4ea46b}*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--text);font-family:system-ui,-apple-system,Segoe UI,Roboto,sans-serif}.wrap{max-width:1180px;margin:auto;padding:24px}.head{display:grid;grid-template-columns:1fr auto 1fr;align-items:center;gap:12px;margin-bottom:22px}.head-left{justify-self:start;display:flex;gap:8px;flex-wrap:wrap}.head-right{justify-self:end}.head h1{margin:0;font-size:1.55rem;text-align:center;text-transform:uppercase;letter-spacing:.12em;font-variant-caps:all-small-caps}.btn{border:1px solid var(--border);background:#1b1f24;color:#eee;border-radius:10px;padding:10px 14px;cursor:pointer;font-weight:700}.btn.primary{background:var(--accent);border-color:var(--accent)}.btn.ghost{opacity:.75}.layout{display:grid;grid-template-columns:minmax(330px,.92fr) minmax(440px,1.08fr);gap:20px;align-items:start}.panel{background:var(--panel);border:1px solid var(--border);border-radius:18px;padding:17px}.panel h2{margin:0 0 6px;font-size:1.05rem}.note{font-size:.82rem;color:var(--muted);line-height:1.45}.label{font-size:.72rem;text-transform:uppercase;letter-spacing:.08em;color:var(--muted);margin:17px 0 7px}.seg{display:flex;gap:8px;flex-wrap:wrap}.seg button,.typebtn,.pill{border:1px solid #3b4047;background:#1b1f24;color:#eee;border-radius:999px;padding:8px 12px;cursor:pointer;font-weight:750}.seg button.on,.typebtn.on{background:color-mix(in srgb,var(--accent) 30%,#1b1f24);border-color:var(--accent);box-shadow:inset 0 0 0 1px var(--accent)}.types{display:grid;grid-template-columns:repeat(4,1fr);gap:8px}.typebtn{border-radius:11px}.search{width:100%;border:1px solid #3b4047;background:#0e1013;color:#eee;border-radius:11px;padding:11px 12px;font-size:1rem;outline:none}.choices{display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));gap:8px;margin-top:12px;max-height:300px;overflow:auto;padding-right:2px}.choicecheck{display:flex;align-items:flex-start;gap:9px;border:1px solid #3b4047;background:#171a1f;color:#eee;border-radius:11px;padding:9px 10px;cursor:pointer;font-size:.82rem;font-weight:700;line-height:1.25}.choicecheck:hover{border-color:#555c66}.choicecheck.on{border-color:var(--ok);background:color-mix(in srgb,var(--ok) 14%,#171a1f)}.choicecheck input{margin:1px 0 0;accent-color:var(--ok);flex:0 0 auto}.choicecheck span{min-width:0;overflow-wrap:anywhere}.yearbox{display:grid;grid-template-columns:1fr auto 1fr;gap:10px;align-items:center;margin-top:10px}.yearbox input{width:100%;border:1px solid #3b4047;background:#0e1013;color:#eee;border-radius:10px;padding:10px;font:700 1rem ui-monospace,monospace;text-align:center}.actions{display:flex;gap:10px;justify-content:space-between;margin-top:20px;flex-wrap:wrap}.summary{display:flex;flex-direction:column;gap:9px;margin-top:12px}.criterion{display:grid;grid-template-columns:auto 1fr auto;gap:10px;align-items:start;background:var(--panel2);border:1px solid var(--border);border-radius:12px;padding:11px 12px}.sign{font-size:1.1rem;font-weight:900;line-height:1;color:var(--ok)}.criterion.exclude .sign{color:#d77a7a}.ctitle{font-weight:800}.cvals{font-size:.82rem;color:#c9cdd2;margin-top:3px;line-height:1.35}.x{border:0;background:transparent;color:#aaa;cursor:pointer;font-size:1.1rem}.empty{padding:22px 8px;color:var(--muted);text-align:center}.count{margin-top:15px;padding:11px 12px;border:1px solid var(--border);border-radius:12px;background:#0f1216;font-size:.84rem;color:var(--muted)}.footer-note{margin-top:16px;font-size:.78rem;color:var(--muted);opacity:.72;text-align:center}.filtered-actions{display:flex;justify-content:center;margin-top:18px}.filtered-actions .btn{min-width:220px}.tag-working{display:inline-flex;align-items:center;gap:8px}.tag-working:before{content:'';width:10px;height:10px;border:2px solid #ffffff38;border-top-color:var(--accent);border-radius:50%;animation:spin .8s linear infinite}@keyframes spin{to{transform:rotate(360deg)}}@media(max-width:800px){.layout{grid-template-columns:1fr}.head{grid-template-columns:1fr}.head h1{grid-row:1}.head-left{grid-row:2;justify-self:stretch}.head-right{grid-row:3;justify-self:stretch}.head-right .btn{width:100%}}
</style></head><body><div class="wrap"><div class="head"><div class="head-left"><button class="btn" onclick="location.href='/'">← Retour à la musique</button><button class="btn" onclick="location.href='/settings'">↑ Retour aux réglages</button></div><h1>Filtres</h1><div class="head-right"><button class="btn" onclick="clearAll()">Effacer les filtres</button></div></div><div class="layout"><section class="panel"><h2 id="filterTitle">Filtre 1</h2><div class="note">Construis tes filtres un par un. Ils se combinent automatiquement.</div><div class="label">Ce filtre doit…</div><div class="seg"><button id="inc" class="on" onclick="setMode('include')">Inclure</button><button id="exc" onclick="setMode('exclude')">Exclure</button></div><div class="label">Type</div><div class="types"><button id="ta" class="typebtn on" onclick="setType('trackartist')">Artiste</button><button id="taa" class="typebtn" onclick="setType('albumartist')">Artiste de l’album</button><button id="tg" class="typebtn" onclick="setType('genre')">Genre</button><button id="ty" class="typebtn" onclick="setType('year')">Année</button></div><div id="editor"></div><div class="actions"><button class="btn ghost" onclick="finish(false)">Terminé</button><button class="btn primary" onclick="finish(true)">Filtre suivant →</button></div><div id="matchCount" class="count">Lecture de la bibliothèque…</div></section><section class="panel"><h2>Filtres actifs</h2><div class="note">Le <b>+</b> inclut ; le <b>−</b> exclut. Tous les critères actifs se combinent.</div><div id="summary" class="summary"></div><div class="filtered-actions"><button class="btn primary" onclick="location.href='/'">Voir la liste filtrée →</button></div><div class="footer-note">Exemple : + Genre Classique · − Artiste Karajan · + Année 1960–1980.</div></section></div></div><script>
let meta={trackartists:[],albumartists:[],genres:[],year_min:null,year_max:null},filters=[],draft={mode:'include',type:'trackartist',values:[],from:null,to:null};
const esc=s=>String(s??'').replace(/[&<>\"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','\"':'&quot;'}[c]));
function setMode(m){draft.mode=m;inc.classList.toggle('on',m==='include');exc.classList.toggle('on',m==='exclude')}
function setType(t){draft.type=t;draft.values=[];draft.from=null;draft.to=null;[['trackartist','ta'],['albumartist','taa'],['genre','tg'],['year','ty']].forEach(([x,id])=>document.getElementById(id).classList.toggle('on',x===t));renderEditor()}
function renderEditor(){let e=editor;if(draft.type==='year'){let mn=meta.year_min||1900,mx=meta.year_max||new Date().getFullYear();e.innerHTML=`<div class="label">Période</div><div class="yearbox"><input id="yf" type="number" placeholder="${mn}" value="${draft.from??''}" oninput="draft.from=this.value?Number(this.value):null"><span>à</span><input id="yt" type="number" placeholder="${mx}" value="${draft.to??''}" oninput="draft.to=this.value?Number(this.value):null"></div>`;return}let what=draft.type==='trackartist'?'un ou plusieurs artistes':draft.type==='albumartist'?"un ou plusieurs artistes de l’album":'un ou plusieurs genres';e.innerHTML=`<div class="label">Choisir ${what}</div><input id="q" class="search" placeholder="Tape quelques lettres…" oninput="renderChoices(this.value);keepChoicesVisible()" onfocus="keepChoicesVisible(true)"><div id="choices" class="choices"></div>`;renderChoices('');setTimeout(()=>keepChoicesVisible(false),0)}
function renderChoices(q=''){let arr=draft.type==='trackartist'?meta.trackartists:draft.type==='albumartist'?meta.albumartists:meta.genres,qq=String(q).trim().toLocaleLowerCase('fr'),shown=arr.filter(x=>!qq||x.toLocaleLowerCase('fr').includes(qq)).slice(0,80),box=choices;if(!box)return;box.innerHTML=shown.length?shown.map(x=>{let sel=draft.values.some(v=>v.toLocaleLowerCase('fr')===x.toLocaleLowerCase('fr'));return `<label class="choicecheck ${sel?'on':''}"><input type="checkbox" ${sel?'checked':''} onchange='toggleValue(${JSON.stringify(x)})'><span>${esc(x)}</span></label>`}).join(''):'<div class="empty">Aucune correspondance.</div>'}
function keepChoicesVisible(scroll=false){let inp=document.getElementById('q'),box=document.getElementById('choices');if(!inp||!box)return;let vv=window.visualViewport;let vh=vv?vv.height:window.innerHeight;let top=box.getBoundingClientRect().top;let room=Math.max(110,Math.floor(vh-top-18));box.style.maxHeight=Math.min(300,room)+'px';if(scroll)setTimeout(()=>inp.scrollIntoView({block:'start',behavior:'smooth'}),80)}
if(window.visualViewport){visualViewport.addEventListener('resize',()=>keepChoicesVisible(false));visualViewport.addEventListener('scroll',()=>keepChoicesVisible(false))}else window.addEventListener('resize',()=>keepChoicesVisible(false));
function toggleValue(v){let i=draft.values.findIndex(x=>x.toLocaleLowerCase('fr')===v.toLocaleLowerCase('fr'));if(i>=0)draft.values.splice(i,1);else draft.values.push(v);renderChoices(q?.value||'')}
function validDraft(){return draft.type==='year'?(draft.from!=null||draft.to!=null):draft.values.length>0}
async function finish(next){if(!validDraft()){matchCount.textContent='Choisis au moins une valeur pour ce filtre.';return}let f=JSON.parse(JSON.stringify(draft));if(f.type==='year'&&f.from!=null&&f.to!=null&&f.from>f.to)[f.from,f.to]=[f.to,f.from];filters.push(f);await save();draft={mode:'include',type:'trackartist',values:[],from:null,to:null};setMode('include');setType('trackartist');filterTitle.textContent='Filtre '+(filters.length+1);if(!next)matchCount.textContent='Filtre enregistré. Tu peux revenir à la musique ou en ajouter un autre.'}
function renderSummary(){if(!filters.length){summary.innerHTML='<div class="empty">Aucun filtre actif. Toute la bibliothèque reste visible.</div>';return}summary.innerHTML=filters.map((f,i)=>{let vals=f.type==='year'?`${f.from??'…'}–${f.to??'…'}`:(f.values||[]).join(', '),name=f.type==='trackartist'?'Artiste':(f.type==='albumartist'||f.type==='artist')?'Artiste de l’album':f.type==='genre'?'Genre':'Année';return `<div class="criterion ${f.mode==='exclude'?'exclude':''}"><div class="sign">${f.mode==='exclude'?'−':'+'}</div><div><div class="ctitle">${name}</div><div class="cvals">${esc(vals)}</div></div><button class="x" onclick="removeFilter(${i})">×</button></div>`}).join('')}
async function removeFilter(i){filters.splice(i,1);await save();filterTitle.textContent='Filtre '+(filters.length+1)}
async function save(){let r=await fetch('/api/filters',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({filters})}),d=await r.json();filters=d.filters||filters;renderSummary();matchCount.textContent=d.message||'Filtres enregistrés.'}
async function clearAll(){filters=[];await save();draft={mode:'include',type:'trackartist',values:[],from:null,to:null};setMode('include');setType('trackartist');filterTitle.textContent='Filtre 1'}
async function load(){matchCount.innerHTML='<span class="tag-working">Récupération des tags en cours… Va prendre un café (mais un court suffira).</span>';let [m,f]=await Promise.all([fetch('/api/filter-metadata',{cache:'no-store'}).then(r=>r.json()),fetch('/api/filters',{cache:'no-store'}).then(r=>r.json())]);meta=m||meta;filters=f.filters||[];renderEditor();renderSummary();filterTitle.textContent='Filtre '+(filters.length+1);matchCount.textContent=f.message||`${meta.trackartists.length} artistes · ${meta.albumartists.length} artistes de l’album · ${meta.genres.length} genres disponibles.`}
load().catch(e=>{matchCount.textContent='Impossible de lire les métadonnées de la bibliothèque.';console.error(e)});
</script></body></html>'''
HTML_APPEARANCE=r'''<!doctype html><html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>MP3F — Apparence</title><style>
:root{color-scheme:dark;--nb:#0b0c0e;--np:#17191d;--na:#8b1e2d;--pb:#0b0c0e;--pp:#121417;--pa:#8b1e2d}*{box-sizing:border-box}body{margin:0;background:#0b0c0e;color:#f3f3f3;font-family:system-ui,-apple-system,sans-serif}.wrap{max-width:1180px;margin:auto;padding:24px}.head{display:grid;grid-template-columns:1fr auto 1fr;align-items:center;gap:12px;margin-bottom:22px}.head-left{justify-self:start;display:flex;align-items:center;gap:8px;flex-wrap:wrap}.head-right{justify-self:end}.head h1{margin:0;font-size:1.55rem;text-align:center;text-transform:uppercase;letter-spacing:.12em;font-variant-caps:all-small-caps}.spacer{flex:1}.btn{border:1px solid #3b4047;background:#1b1f24;color:#eee;border-radius:10px;padding:10px 14px;cursor:pointer;font-weight:700}.btn.primary{background:var(--na);border-color:var(--na)}.layout{display:grid;grid-template-columns:minmax(300px,.88fr) minmax(430px,1.12fr);gap:20px;align-items:start}.col{display:flex;flex-direction:column;gap:12px;min-width:0}.section{background:#121519;border:1px solid #30353b;border-radius:16px;padding:14px}.section h2{font-size:1rem;margin:0 0 5px}.note{font-size:.82rem;opacity:.62;margin-bottom:14px}.row{display:grid;grid-template-columns:1fr auto;gap:10px;align-items:center;padding:9px 0;border-top:1px solid #252a30}.row:first-of-type{border-top:0}.row label{font-weight:650}.colorbtn{display:flex;align-items:center;gap:9px;border:1px solid #3b4047;background:#1b1f24;color:#eee;border-radius:10px;padding:6px 10px 6px 7px;cursor:pointer;font-weight:700}.swatch{width:30px;height:26px;border-radius:7px;border:1px solid #ffffff42;box-shadow:inset 0 0 0 1px #0005}.preview{display:grid;gap:14px}.mock{border:1px solid #30353b;border-radius:18px;overflow:hidden;box-shadow:0 18px 55px #0008}.mock-nav{background:var(--nb);padding:18px}.mock-title{font-weight:850;font-size:1.02rem;margin-bottom:10px}.cards{display:grid;grid-template-columns:minmax(115px,170px) 1fr;gap:14px;align-items:center}.card{background:var(--np);border:1px solid color-mix(in srgb,var(--np) 70%,white);border-radius:12px;padding:10px}.art{aspect-ratio:1;border-radius:8px;background:linear-gradient(135deg,var(--na),#222);margin-bottom:7px}.line{height:7px;border-radius:99px;background:#ffffff38;margin:5px 0}.line.short{width:62%}.preview-copy{font-size:.82rem;opacity:.66;line-height:1.45}.navpill{display:inline-block;margin-top:12px;background:var(--na);padding:7px 12px;border-radius:999px;font-weight:750}.player-manual-preview{display:block}.player-manual-preview.hidden{display:none}.player-manual-preview.bar-mode .progress,.player-manual-preview.bar-mode .mini{display:none}.manual-preview-card{background:var(--pb);padding:12px}.playergrid{display:grid;grid-template-columns:82px 1fr;gap:12px;align-items:center}.cover{aspect-ratio:1;border-radius:11px;background:linear-gradient(145deg,var(--pa),#25282d)}.panel{background:var(--pp);border:1px solid color-mix(in srgb,var(--pp) 70%,white);border-radius:12px;padding:10px}.progress{height:8px;border-radius:99px;background:#343941;overflow:hidden;margin:9px 0}.progress>div{height:100%;width:63%;background:var(--pa)}.mini{margin-top:10px;background:var(--pp);border:1px solid #3b4047;border-radius:11px;padding:8px 10px;position:relative;overflow:hidden}.mini:before{content:'';position:absolute;inset:0 36% 0 0;background:color-mix(in srgb,var(--pa) 28%,transparent)}.mini span{position:relative;font-weight:700;font-size:.86rem}.status{font-size:.8rem;opacity:.65;margin-top:8px;min-height:1.2em}.warn{font-size:.76rem;opacity:.48;margin-top:12px}.adaptive-box{text-align:center;margin:0 0 12px}.adaptive-row{display:flex;align-items:center;justify-content:space-between;gap:12px;margin:0 0 7px}.adaptive-left{display:flex;align-items:center;gap:7px;flex-wrap:wrap}.adaptive-right{margin-left:auto}.adaptive-btn{border:1px solid #3b4047;background:#1b1f24;color:#eee;border-radius:999px;padding:8px 11px;cursor:pointer;font-weight:750;font-size:.78rem}.adaptive-btn.on{border-color:var(--pa);box-shadow:inset 0 0 0 1px var(--pa);background:color-mix(in srgb,var(--pa) 24%,#1b1f24)}.adaptive-hint{font-size:.75rem;opacity:.58;line-height:1.3;margin:0}.manual-colors{transition:opacity .18s ease,filter .18s ease}.manual-colors.dimmed{opacity:.34;filter:saturate(.55);pointer-events:none}.manual-colors.dimmed .colorbtn{cursor:default}
.mix-backdrop{position:fixed;inset:0;background:#000a;display:none;align-items:center;justify-content:center;padding:18px;z-index:100}.mix-backdrop.show{display:flex}.mixer{width:min(520px,96vw);background:#121519;border:1px solid #3b4047;border-radius:18px;box-shadow:0 24px 80px #000d;padding:18px}.mix-head{display:flex;align-items:center;gap:10px;margin-bottom:16px}.mix-head h2{margin:0;font-size:1.15rem}.mix-preview{height:72px;border-radius:13px;border:1px solid #ffffff36;margin-bottom:14px}.mix-main{display:grid;grid-template-columns:100px 1fr;gap:14px;align-items:center}.mix-picker{width:100px;height:72px;border:0;background:transparent;padding:0;cursor:pointer}.mix-hex{width:100%;background:#0e1013;color:#eee;border:1px solid #3b4047;border-radius:10px;padding:10px;font:700 1rem ui-monospace,monospace;text-transform:uppercase}.slider-row{display:grid;grid-template-columns:22px 1fr 44px;gap:9px;align-items:center;margin-top:10px}.slider-row input[type=range]{width:100%;height:10px;border-radius:99px;appearance:none;-webkit-appearance:none;outline:none}.slider-row input[type=range]::-webkit-slider-thumb{-webkit-appearance:none;appearance:none;width:20px;height:20px;border-radius:50%;background:#f4f4f4;border:2px solid #222;box-shadow:0 1px 5px #0008;cursor:pointer}.slider-row input[type=range]::-moz-range-thumb{width:18px;height:18px;border-radius:50%;background:#f4f4f4;border:2px solid #222;cursor:pointer}.slider-row output{text-align:right;font-variant-numeric:tabular-nums;opacity:.75}.mix-actions{display:flex;gap:10px;justify-content:flex-end;margin-top:18px;flex-wrap:wrap}
@media(max-width:800px){.layout{grid-template-columns:1fr}.cards{grid-template-columns:110px 1fr}.playergrid{grid-template-columns:72px 1fr}}

/* APK_008 — boutons Lecture = lancement immédiat de la playlist. */
.fp-first-scan{position:relative;overflow:hidden}
.fp-first-scan .scan-orbit{position:relative;width:58px;height:58px;display:grid;place-items:center;flex:0 0 58px}
.fp-first-scan .scan-orbit .spin{width:46px!important;height:46px!important;border-width:4px!important}
.fp-first-scan .scan-note{position:absolute;font-size:1.15rem;font-weight:900;line-height:1;color:var(--accent);text-shadow:0 0 16px color-mix(in srgb,var(--accent) 55%,transparent)}
.fp-first-scan .scan-panel{width:min(470px,92vw)!important;padding:22px 22px 20px!important;border-radius:20px!important;background:linear-gradient(155deg,rgba(31,35,41,.96),rgba(17,19,23,.92))!important;box-shadow:0 16px 44px rgba(0,0,0,.28),inset 0 0 0 1px rgba(255,255,255,.025)}
.fp-first-scan .scan-title{font-size:1.48rem!important;letter-spacing:-.02em}
.fp-first-scan .scan-sub{font-size:1.06rem!important;line-height:1.45!important;opacity:.82!important}
.fp-first-scan .scan-counter{font-size:1.04rem!important;margin-top:14px!important}
.scan-progress-track{height:8px;margin:13px 0 8px;border-radius:999px;overflow:hidden;background:rgba(255,255,255,.09)}
.scan-progress-bar{width:6%;height:100%;border-radius:inherit;background:var(--accent);transition:width .25s ease}
.scan-hint{font-size:.78rem;opacity:.55;line-height:1.35;margin-top:8px}
@media(max-width:700px) and (orientation:portrait){
  body.fp-album-view:not(.force-landscape) .mobile-player-topnav .tab{min-height:42px;padding:10px 15px!important;font-size:.98rem!important;font-weight:760!important}
  body.fp-album-view:not(.force-landscape) .mobile-mode-choices{top:50%!important;transform:translateY(-50%)!important;gap:10px!important}
  body.fp-album-view:not(.force-landscape) .mobile-mode-btn{min-height:42px!important;font-size:.82rem!important;font-weight:700!important}
}

</style></head><body><div class="wrap"><div class="head"><div class="head-left"><button class="btn" onclick="location.href='/'">← Retour à la musique</button><button class="btn" onclick="location.href='/settings'">↑ Retour aux réglages</button></div><h1>Apparence</h1><div class="head-right"><button class="btn" onclick="resetAllColors()">Restaurer les valeurs par défaut</button></div></div><div class="layout"><div class="col"><section class="section"><h2>Artistes & Albums</h2><div class="note">Les couleurs de navigation sont indépendantes du lecteur.</div><div class="row"><label>Fond</label><button class="colorbtn" onclick="openMixer('nav_bg','Fond — Artistes & Albums')"><span id="nav_bg_swatch" class="swatch"></span>Modifier</button></div><div class="row"><label>Blocs / cartes</label><button class="colorbtn" onclick="openMixer('nav_panel','Blocs / cartes — Artistes & Albums')"><span id="nav_panel_swatch" class="swatch"></span>Modifier</button></div><div class="row"><label>Accent</label><button class="colorbtn" onclick="openMixer('nav_accent','Accent — Artistes & Albums')"><span id="nav_accent_swatch" class="swatch"></span>Modifier</button></div></section><div class="preview"><div class="mock mock-nav"><div class="mock-title">Artistes / Albums — aperçu en direct</div><div class="cards"><div class="card"><div class="art"></div><div class="line"></div><div class="line short"></div></div><div class="preview-copy">Un seul exemple suffit ici : les trois anciennes cartes montraient exactement la même palette.</div></div><div class="navpill">Albums</div></div></div></div><div class="col"><section class="section"><h2>Lecture & bandeau</h2><div class="note">Le bloc Lecture et le bandeau inférieur peuvent avoir leur propre ambiance.</div><div class="adaptive-box"><div class="adaptive-row"><div class="adaptive-left"><button id="adaptiveOff" class="adaptive-btn" onclick="setAdaptive('off')">Manuel</button><button id="adaptiveBar" class="adaptive-btn" onclick="setAdaptive('bar')">Adaptatif (bandeau seulement)</button></div><div class="adaptive-right"><button id="adaptiveFull" class="adaptive-btn" onclick="setAdaptive('full')">Adaptatif complet</button></div></div><div class="adaptive-hint">Bandeau seulement : le bloc Lecture conserve tes couleurs manuelles. Adaptatif complet : bloc et bandeau suivent la pochette.</div></div><div id="manualColors" class="manual-colors"><div class="row"><label>Fond</label><button class="colorbtn" onclick="openMixer('player_bg','Fond — Lecture & bandeau')"><span id="player_bg_swatch" class="swatch"></span>Modifier</button></div><div class="row"><label>Blocs</label><button class="colorbtn" onclick="openMixer('player_panel','Blocs — Lecture & bandeau')"><span id="player_panel_swatch" class="swatch"></span>Modifier</button></div><div class="row"><label>Accent</label><button class="colorbtn" onclick="openMixer('player_accent','Accent — Lecture & bandeau')"><span id="player_accent_swatch" class="swatch"></span>Modifier</button></div></div></section><div id="playerManualPreview" class="player-manual-preview"><div class="mock manual-preview-card"><div class="mock-title">Lecture — aperçu en direct</div><div class="playergrid"><div class="cover"></div><div class="panel"><div class="line"></div><div class="line short"></div><div class="progress"><div></div></div><div class="line"></div></div></div><div class="mini"><span>♪ Bandeau de lecture</span></div></div></div><div id="status" class="status">Les modifications sont enregistrées automatiquement.</div><div class="warn">Beta4.10 — navigation Apparence harmonisée avec la page Réglages.</div></div></div></div>
<div id="mixBackdrop" class="mix-backdrop" onclick="if(event.target===this)closeMixer()"><div class="mixer"><div class="mix-head"><h2 id="mixTitle">Couleur</h2><div class="spacer"></div><button class="btn" onclick="closeMixer()">Fermer</button></div><div id="mixPreview" class="mix-preview"></div><div class="mix-main"><input id="mixPicker" class="mix-picker" type="color"><div><div class="note" style="margin:0 0 6px">Valeur hexadécimale</div><input id="mixHex" class="mix-hex" maxlength="7" spellcheck="false"></div></div><div class="slider-row"><b>T</b><input id="mixH" type="range" min="0" max="360"><output id="outH"></output></div><div class="slider-row"><b>S</b><input id="mixS" type="range" min="0" max="100"><output id="outS"></output></div><div class="slider-row"><b>L</b><input id="mixL" type="range" min="0" max="100"><output id="outL"></output></div><div class="note" style="margin:9px 0 0">T = teinte · S = saturation · L = luminosité</div><div class="mix-actions"><button class="btn" onclick="resetCurrentColor()">Réinitialiser cette couleur</button><button class="btn primary" onclick="closeMixer()">Terminé</button></div></div></div>
<script>
const defaults={nav_bg:'#0b0c0e',nav_panel:'#17191d',nav_accent:'#8b1e2d',player_bg:'#0b0c0e',player_panel:'#121417',player_accent:'#8b1e2d'};let prefs={},timer=null,currentKey=null,adaptive='off';const keys=Object.keys(defaults);
function valid(v){return /^#[0-9a-f]{6}$/i.test(v||'')}
function apply(){let r=document.documentElement;r.style.setProperty('--nb',prefs.nav_bg);r.style.setProperty('--np',prefs.nav_panel);r.style.setProperty('--na',prefs.nav_accent);r.style.setProperty('--pb',prefs.player_bg);r.style.setProperty('--pp',prefs.player_panel);r.style.setProperty('--pa',prefs.player_accent);keys.forEach(k=>{let s=document.getElementById(k+'_swatch');if(s)s.style.background=prefs[k]});['off','bar','full'].forEach(m=>{let b=document.getElementById('adaptive'+(m==='off'?'Off':m==='bar'?'Bar':'Full'));if(b)b.classList.toggle('on',adaptive===m)});let mc=document.getElementById('manualColors');if(mc)mc.classList.toggle('dimmed',adaptive!=='off');let mp=document.getElementById('playerManualPreview');if(mp){mp.classList.toggle('hidden',adaptive==='full');mp.classList.toggle('bar-mode',adaptive==='bar')}}
function schedule(){clearTimeout(timer);document.getElementById('status').textContent='Enregistrement…';timer=setTimeout(save,180)}
async function save(){try{let body=Object.fromEntries(keys.map(k=>[k,prefs[k]]));body.adaptive=adaptive;await fetch('/api/ui-prefs',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});document.getElementById('status').textContent=adaptive==='off'?'Enregistré — appliqué au retour dans le lecteur.':'Enregistré — la pochette pilotera automatiquement les couleurs de lecture.'}catch(e){document.getElementById('status').textContent='Impossible d’enregistrer les couleurs.'}}
function hexToRgb(h){h=h.replace('#','');return [parseInt(h.slice(0,2),16),parseInt(h.slice(2,4),16),parseInt(h.slice(4,6),16)]}
function rgbToHex(r,g,b){return '#'+[r,g,b].map(x=>Math.max(0,Math.min(255,Math.round(Number(x)||0))).toString(16).padStart(2,'0')).join('')}
function rgbToHsl(r,g,b){r/=255;g/=255;b/=255;let mx=Math.max(r,g,b),mn=Math.min(r,g,b),h=0,s=0,l=(mx+mn)/2,d=mx-mn;if(d){s=l>.5?d/(2-mx-mn):d/(mx+mn);switch(mx){case r:h=((g-b)/d+(g<b?6:0));break;case g:h=(b-r)/d+2;break;default:h=(r-g)/d+4}h*=60}return [Math.round(h),Math.round(s*100),Math.round(l*100)]}
function hslToRgb(h,s,l){h=((Number(h)%360)+360)%360;s=Math.max(0,Math.min(100,Number(s)))/100;l=Math.max(0,Math.min(100,Number(l)))/100;let c=(1-Math.abs(2*l-1))*s,x=c*(1-Math.abs((h/60)%2-1)),m=l-c/2,r=0,g=0,b=0;if(h<60){r=c;g=x}else if(h<120){r=x;g=c}else if(h<180){g=c;b=x}else if(h<240){g=x;b=c}else if(h<300){r=x;b=c}else{r=c;b=x}return [(r+m)*255,(g+m)*255,(b+m)*255]}
function setPref(k,v){if(!valid(v))return;prefs[k]=v.toLowerCase();apply();schedule()}
function setAdaptive(mode){if(!['off','bar','full'].includes(mode))mode='off';adaptive=mode;apply();schedule()}
function updateSliderPaint(h,s,l){document.getElementById('mixH').style.background='linear-gradient(90deg,#f00,#ff0,#0f0,#0ff,#00f,#f0f,#f00)';document.getElementById('mixS').style.background=`linear-gradient(90deg,hsl(${h} 0% ${l}%),hsl(${h} 100% ${l}%))`;document.getElementById('mixL').style.background=`linear-gradient(90deg,#000,hsl(${h} ${s}% 50%),#fff)`}
function fillMixer(v,updatePref){if(!valid(v))return;let [r,g,b]=hexToRgb(v),[h,sat,lum]=rgbToHsl(r,g,b);document.getElementById('mixPicker').value=v;document.getElementById('mixHex').value=v.toUpperCase();document.getElementById('mixH').value=h;document.getElementById('mixS').value=sat;document.getElementById('mixL').value=lum;document.getElementById('outH').value=h+'°';document.getElementById('outS').value=sat+'%';document.getElementById('outL').value=lum+'%';document.getElementById('mixPreview').style.background=v;updateSliderPaint(h,sat,lum);if(updatePref&&currentKey)setPref(currentKey,v)}
function openMixer(k,title){currentKey=k;document.getElementById('mixTitle').textContent=title;fillMixer(prefs[k],false);document.getElementById('mixBackdrop').classList.add('show')}
function closeMixer(){document.getElementById('mixBackdrop').classList.remove('show');currentKey=null}
function slidersChanged(){let h=document.getElementById('mixH').value,sat=document.getElementById('mixS').value,lum=document.getElementById('mixL').value,[r,g,b]=hslToRgb(h,sat,lum),v=rgbToHex(r,g,b);fillMixer(v,true)}
document.getElementById('mixPicker').addEventListener('input',e=>fillMixer(e.target.value,true));
['mixH','mixS','mixL'].forEach(id=>document.getElementById(id).addEventListener('input',slidersChanged));
document.getElementById('mixHex').addEventListener('change',e=>{let v=e.target.value.trim();if(v && v[0]!=='#')v='#'+v;if(valid(v))fillMixer(v,true);else if(currentKey)fillMixer(prefs[currentKey],false)});
function resetCurrentColor(){if(currentKey)fillMixer(defaults[currentKey],true)}
function resetAllColors(){keys.forEach(k=>prefs[k]=defaults[k]);adaptive='off';apply();if(currentKey)fillMixer(prefs[currentKey],false);schedule()}
async function load(){let p=await fetch('/api/ui-prefs',{cache:'no-store'}).then(r=>r.json());keys.forEach(k=>prefs[k]=valid(p[k])?p[k].toLowerCase():defaults[k]);adaptive=(p.adaptive===true?'full':(['off','bar','full'].includes(p.adaptive)?p.adaptive:'off'));apply()}
load();
</script></body></html>'''

# Single source of truth for the displayed version in Diag & Dev and its settings tile.
# VERSION and ANDROID_BUILD are synchronized from version.properties at build time.
_CURRENT_BUILD_LABEL = f"Virtuoso {VERSION} · {ANDROID_BUILD}"
HTML_SETTINGS = HTML_SETTINGS.replace('__VIRTUOSO_CURRENT_BUILD__', _CURRENT_BUILD_LABEL)
HTML_DIAGNOSTIC = HTML_DIAGNOSTIC.replace('__VIRTUOSO_CURRENT_BUILD__', _CURRENT_BUILD_LABEL)

HTML_NAV=HTML_NAV.replace('__FREDPLAYER_VERSION__', VERSION)

# 0.880 — bandeau de diagnostic des scans (données réelles du bridge SAF).
# Affichage seulement pendant une indexation ou tant qu'une erreur subsiste.
SCAN_DIAG_WIDGET = r"""<style>
#virtuosoScanDiag{position:fixed;z-index:99998;bottom:8px;left:8px;right:8px;max-width:780px;margin:auto;padding:9px 13px;background:#17202aee;color:#f4f4f4;border:1px solid #758796;border-radius:11px;box-shadow:0 4px 18px #0008;font:12px/1.35 system-ui;display:none;pointer-events:auto}
#virtuosoScanDiag strong{font-weight:700}#virtuosoScanDiag small{display:block;opacity:.8;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
#virtuosoScanDiag .warn{color:#ffca88}
</style><aside id="virtuosoScanDiag" role="status" aria-live="off"><strong id="vsdTitle">Analyse locale</strong><div id="vsdNumbers"></div><small id="vsdFile"></small></aside>
<script>(function(){let req=false;async function tick(){if(req||document.hidden)return;req=true;try{const r=await fetch('/api/local-status',{cache:'no-store'});if(!r.ok)return;const s=await r.json();const e=document.getElementById('virtuosoScanDiag');if(!e)return;const active=!!s.scanning,err=String(s.error||'');e.style.display=active||err?'block':'none';if(!active&&!err)return;document.getElementById('vsdTitle').textContent=active?'⟳ Indexation SAF en cours':'⚠ Dernière erreur SAF';const fmt=v=>Number(v||0).toLocaleString('fr-FR');document.getElementById('vsdNumbers').textContent='Entrées parcourues : '+fmt(s.files_seen)+' · Pistes lues : '+fmt(s.audio_seen)+' · Réutilisées : '+fmt(s.reused)+' · Publiées : '+fmt(s.published)+' · Erreurs : '+fmt(s.errors);const fn=document.getElementById('vsdFile');fn.textContent=err?'Erreur : '+err:(s.current?'Fichier : '+s.current:'Préparation / publication du catalogue…');fn.className=err?'warn':'';}catch(e){}finally{req=false}}setInterval(tick,1300);setTimeout(tick,400)})();</script>"""
HTML = HTML.replace('</body></html>', SCAN_DIAG_WIDGET + '</body></html>')
HTML_NAV = HTML_NAV.replace('</body></html>', SCAN_DIAG_WIDGET + '</body></html>')

# 0.961-2: read-only, compact test badge. No change to playback controls.
# 0.961-4: read-only USB Stitch state overlay; the USB backend publishes stage names.
USB_STITCH_DIAG_WIDGET = r"""<style>
#usbStitchDiag{position:fixed;right:12px;bottom:86px;z-index:99998;display:none;
background:#17202aee;color:#f4f4f4;border:1px solid #71899a;border-radius:8px;
padding:6px 10px;font:11px/1.5 system-ui;pointer-events:none;max-width:320px}
</style><div id="usbStitchDiag"></div>
<script>(function(){let busy=false;async function poll(){if(busy||document.hidden)return;busy=true;
try{let r=await fetch('/api/state',{cache:'no-store'});if(!r.ok)return;
let s=await r.json(),el=document.getElementById('usbStitchDiag');if(!el)return;
let show=s.audio_engine==='virtuoso'&&s.mode==='gapless'&&
(s.gapless_prepare_state==='preparing'||s.gapless_prepare_state==='usb_streaming'||s.active);
el.style.display=show?'block':'none';if(!show)return;
let stage=s.usb_message||s.gapless_prepare_state||'Préparation';
let age=Number(s.gapless_prepare_seconds||0);
el.textContent='USB Stitch 0.961-4 · '+stage+(age>0?' · '+age.toFixed(1)+' s':'');
}catch(e){}finally{busy=false}}setInterval(poll,700);setTimeout(poll,350)})();</script>"""
HTML = HTML.replace('</body></html>', USB_STITCH_DIAG_WIDGET + '</body></html>')
HTML_NAV = HTML_NAV.replace('</body></html>', USB_STITCH_DIAG_WIDGET + '</body></html>')

NATIVE_GAPLESS_DIAG_WIDGET = r"""<style>
#nativeGaplessDiag{position:fixed;right:12px;bottom:86px;z-index:99997;display:none;
background:#17202ae8;color:#f4f4f4;border:1px solid #758796;border-radius:8px;
padding:5px 9px;font:11px/1.4 system-ui;pointer-events:none;box-shadow:0 2px 8px #0005}
</style><div id="nativeGaplessDiag" aria-live="off"></div>
<script>(function(){let pending=false;async function tick(){if(pending||document.hidden)return;
pending=true;try{let r=await fetch('/api/state',{cache:'no-store'});if(!r.ok)return;
let s=await r.json(),el=document.getElementById('nativeGaplessDiag');if(!el)return;
let show=s.audio_output==='android'&&s.mode==='normal'&&s.native_transition_count!==undefined&&s.active;
el.style.display=show?'block':'none';if(!show)return;
el.textContent='Gapless test · Prêt : '+Number(s.native_prepare_count||0)+
' | Natif : '+Number(s.native_transition_count||0)+
' | Repli : '+Number(s.native_fallback_count||0)+
' | Échecs : '+Number(s.native_prepare_failures||0);
}catch(e){}finally{pending=false}}setInterval(tick,600);setTimeout(tick,400)})();</script>"""
HTML_NAV = HTML_NAV.replace('</body></html>', NATIVE_GAPLESS_DIAG_WIDGET + '</body></html>')

HTML_LOCAL_SOURCES = HTML_LOCAL_SOURCES.replace('</body></html>', SCAN_DIAG_WIDGET + '</body></html>')


HTML_USB_0815 = '<!doctype html><html lang="fr"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Virtuoso 0.868 — USB</title><style>body{font:16px system-ui;background:#111;color:#eee;margin:24px;max-width:840px}button,select{font:inherit;padding:11px;margin:4px;border-radius:8px}pre{white-space:pre-wrap;overflow-wrap:anywhere;background:#222;padding:14px;max-height:48vh;overflow:auto}.warning{color:#ffdf97}</style><h2>Virtuoso 0.868 — Contrôle USB</h2><p class="warning">Mode diagnostic : réserver l\'interface peut interrompre la sortie audio Android. Essai PCM direct expérimental dans Diag & Dev ; le bit-perfect n\'est pas validé. Après restitution, Android peut exiger de débrancher puis rebrancher le DAC pour rétablir le son.</p><label>DAC USB détecté : <select id="dac"></select></label><p><button id="permission">Demander l\'autorisation</button><button id="claim">Réserver explicitement l\'interface</button><button id="release">Restituer le DAC à Android</button><button onclick="refresh()">Actualiser</button></p><p id="notice" role="status" aria-live="polite"></p><p id="reconnect" class="warning" style="display:none">Virtuoso a fermé sa connexion USB, mais ne peut pas garantir le rétablissement de la sortie audio Android. Si le DAC reste muet, débranche-le puis rebranche-le. Ce comportement peut dépendre de l’appareil et de sa gestion USB.</p><pre id="status"></pre><p><a style="color:#9bd4ff" href="/api/usb/transport-probe">Diagnostic natif usbfs (sans envoi de son)</a></p><p><a style="color:#9bd4ff" href="/api/usb/pcm-probe">Diagnostic PCM et compatibilité UAC2 44,1 kHz (aucun son envoyé)</a></p><details><summary>Rapport audio détaillé</summary><pre id="data"></pre></details><script>async function api(path,body){let r=await fetch(path,{method:\'POST\',headers:{\'Content-Type\':\'application/json\'},body:JSON.stringify(body||{})});let data=await r.json();document.getElementById(\'notice\').textContent=JSON.stringify(data);await refresh();}async function refresh(){try{let r=await fetch(\'/api/usb/devices\',{cache:\'no-store\'});let v=await r.json();let sel=document.getElementById(\'dac\'),old=sel.value;sel.innerHTML=\'\';for(let d of v.devices||[]){let o=document.createElement(\'option\');o.value=d.device_name;o.textContent=d.device_name+\' (\'+d.vendor_id+\':\'+d.product_id+\') — \'+(d.has_permission?\'autorisé\':\'autorisation nécessaire\');sel.append(o)}if([...sel.options].some(o=>o.value===old))sel.value=old;document.getElementById(\'reconnect\').style.display=v.android_audio_reconnection_may_be_required?\'block\':\'none\';document.getElementById(\'status\').textContent=JSON.stringify({interface_claimed:v.interface_claimed,device_name:v.device_name,usb_pcm_engine:v.usb_pcm_engine,bit_perfect_verified:v.bit_perfect_verified,android_audio_reconnection_may_be_required:v.android_audio_reconnection_may_be_required,android_audio_restored_verified:v.android_audio_restored_verified},null,2);let result=await fetch(\'/api/audio-diagnostics\',{cache:\'no-store\'});document.getElementById(\'data\').textContent=JSON.stringify(await result.json(),null,2)}catch(e){document.getElementById(\'notice\').textContent=String(e)}}document.getElementById(\'permission\').onclick=()=>api(\'/api/usb/request-permission\',{device_name:document.getElementById(\'dac\').value});document.getElementById(\'claim\').onclick=()=>{if(confirm(\'Réserver le DAC USB ? Android peut perdre temporairement sa sortie audio. Aucun son direct ne sera joué.\'))api(\'/api/usb/claim\',{device_name:document.getElementById(\'dac\').value})};document.getElementById(\'release\').onclick=()=>api(\'/api/usb/release\',{});refresh()</script></html>'

def _android_audio_bridge_context_0815():
    from java import jclass
    return jclass('fr.fredbottaro.ultimateaudio.AndroidAudioBridge').getContext()

def gapless_stitch_progress():
    """Informational progress only; never alter playback or builder state."""
    sess=STATE.get('session')
    if STATE.get('gapless_prepare_state')!='preparing' or not sess or sess.cancelled:
        return {'gapless_stitch_title':'','gapless_stitch_added_seconds':0,
                'gapless_stitch_total_seconds':0}
    idx=getattr(sess,'stitch_track_index',sess.start_index)
    tracks=STATE.get('items') or []
    title=str(tracks[idx].get('title') or '') if 0<=idx<len(tracks) else ''
    return {'gapless_stitch_title':title,
            'gapless_stitch_added_seconds':getattr(sess,'stitch_added_seconds',0.0),
            'gapless_stitch_total_seconds':getattr(sess,'stitch_total_seconds',0.0)}


class Handler(http.server.BaseHTTPRequestHandler):
    # Le flux Gapless est envoyé progressivement avec Transfer-Encoding: chunked.
    # BaseHTTPRequestHandler répond en HTTP/1.0 par défaut, où le chunked n'est
    # pas défini. Certains renderers le tolèrent quand tout le fichier est déjà
    # disponible, mais le CA1000T peut arrêter une vraie réponse progressive.
    # 3f rend donc explicitement la réponse HTTP/1.1.
    protocol_version="HTTP/1.1"
    def log_message(self,fmt,*args):
        if getattr(self,'path','').startswith('/album.flac'):print('[HTTP]',fmt%args)
    def sendb(self,data,ctype='application/json; charset=utf-8',code=200):
        self.send_response(code);self.send_header('Content-Type',ctype);self.send_header('Content-Length',str(len(data)));self.send_header('Cache-Control','no-store, no-cache, must-revalidate, max-age=0');self.send_header('Pragma','no-cache');self.end_headers();self.wfile.write(data)
    def send_json(self,obj,code=200):self.sendb(json.dumps(obj,ensure_ascii=False).encode(),code=code)
    def do_GET(self):
        p=urllib.parse.urlparse(self.path)
        if p.path=='/':return self.sendb(HTML_NAV.encode(),'text/html; charset=utf-8')
        if p.path=='/virtuoso-authorized':return self.sendb(HTML_VQ_AUTH.encode(),'text/html; charset=utf-8')
        if p.path=='/api/renderer-local-queue':
            try:
                import virtuoso_media_renderer as vq_renderer
                return self.send_json(vq_renderer.local_queue_snapshot())
            except Exception as e:
                return self.send_json({'active':False,'tracks':[], 'error':str(e)},500)
        if p.path=='/api/vq-authorized':
            try:
                import virtuoso_media_renderer as vq_renderer
                return self.send_json({'devices':vq_renderer.authorized_devices()})
            except Exception as e:return self.send_json({'devices':[],'error':str(e)},500)
        if p.path.startswith('/local-stream/'):
            parts=p.path.split('/')
            key=parts[2] if len(parts)>2 else ''
            fp=STATE.get('local_stream_files',{}).get(key,'')
            meta=STATE.get('local_stream_meta',{}).get(key,{})
            path=Path(fp) if fp else None
            if not path: return self.send_error(404)
            try:
                # Pour un SMB progressif, le fichier peut ne pas exister encore au
                # tout premier GET : attendre brièvement les premiers octets.
                deadline=time.monotonic()+5.0
                while not path.exists() and time.monotonic()<deadline: time.sleep(.02)
                if not path.exists(): return self.send_error(404)
                actual=path.stat().st_size
                expected=int(meta.get('expected_size') or 0)
                size=max(actual,expected)
                if size<=0:return self.send_error(404)
                start=0; end=size-1; partial=False
                rh=self.headers.get('Range','')
                if rh.startswith('bytes='):
                    spec=rh[6:].split(',',1)[0].strip()
                    a,b=(spec.split('-',1)+[''])[:2]
                    if a: start=max(0,min(size-1,int(a)))
                    if b: end=max(start,min(size-1,int(b)))
                    partial=True
                length=end-start+1
                ctype='audio/flac' if path.suffix.lower()=='.flac' else ('audio/mpeg' if path.suffix.lower()=='.mp3' else 'application/octet-stream')
                # Si le renderer demande une zone qui n'est pas encore arrivée,
                # attendre le flux SMB plutôt que de renvoyer une réponse tronquée.
                wait_deadline=time.monotonic()+20.0
                while path.stat().st_size<=start and time.monotonic()<wait_deadline: time.sleep(.025)
                if path.stat().st_size<=start:return self.send_error(503)
                self.send_response(206 if partial else 200)
                self.send_header('Content-Type',ctype)
                self.send_header('Accept-Ranges','bytes')
                self.send_header('Content-Length',str(length))
                if partial:self.send_header('Content-Range',f'bytes {start}-{end}/{size}')
                self.send_header('Connection','close')
                self.end_headers()
                with path.open('rb') as f:
                    f.seek(start);left=length;last_progress=time.monotonic();last_pos=start
                    while left>0:
                        data=f.read(min(256*1024,left))
                        if data:
                            self.wfile.write(data);left-=len(data);last_progress=time.monotonic();last_pos+=len(data);continue
                        # EOF provisoire : le fichier progressif continue de grossir.
                        if path.stat().st_size>last_pos: continue
                        if not meta.get('progressive') or time.monotonic()-last_progress>20.0: break
                        time.sleep(.02)
                self.close_connection=True
                return
            except (BrokenPipeError,ConnectionResetError,ConnectionAbortedError):
                self.close_connection=True;return
            except Exception as e:
                print('[Local stream] erreur:',repr(e));return self.send_error(500)
        if p.path.startswith('/local-art/'):
            key=p.path.rsplit('/',1)[-1];fp=STATE.get('local_art_files',{}).get(key,'')
            try:
                data=Path(fp).read_bytes();mime='image/png' if data.startswith(b'\x89PNG') else ('image/webp' if data.startswith(b'RIFF') and b'WEBP' in data[:16] else 'image/jpeg');return self.sendb(data,mime)
            except Exception:return self.send_error(404)
        if p.path in ('/upnp','/sources/dlna','/sources/smb','/destination'):
            mode='mode-dlna' if p.path=='/sources/dlna' else ('mode-smb' if p.path=='/sources/smb' else ('mode-renderer' if p.path=='/destination' else ''))
            heading='Serveurs DLNA' if mode=='mode-dlna' else ('Partages SMB' if mode=='mode-smb' else ('Choisir la destination' if mode=='mode-renderer' else 'Sources et sorties audio'))
            return self.sendb(HTML_UPNP.replace('__MODE__',mode).replace('__HEADING__',heading).encode(),'text/html; charset=utf-8')
        if p.path=='/lecture':return self.sendb(HTML_LECTURE.encode(),'text/html; charset=utf-8')
        if p.path=='/sources':return self.sendb(HTML_SOURCES.encode(),'text/html; charset=utf-8')
        if p.path=='/sources/local':return self.sendb(HTML_LOCAL_SOURCES.encode(),'text/html; charset=utf-8')
        if p.path=='/api/local-sharing':return self.send_json(local_share_state())
        if p.path=='/settings':return self.sendb(HTML_SETTINGS.encode(),'text/html; charset=utf-8')
        if p.path=='/diagnostic':return self.sendb(HTML_DIAGNOSTIC.encode(),'text/html; charset=utf-8')
        if p.path=='/donate':return self.sendb(HTML_DONATE.encode(),'text/html; charset=utf-8')
        if p.path=='/library':return self.sendb(HTML_LIBRARY.encode(),'text/html; charset=utf-8')
        if p.path=='/filters':return self.sendb(HTML_FILTERS.encode(),'text/html; charset=utf-8')
        if p.path=='/appearance':return self.sendb(HTML_APPEARANCE.encode(),'text/html; charset=utf-8')
        if p.path in ('/api/usb/album-status','/api/usb/album-selection','/api/usb/album-formats'):
            if self.client_address[0] not in ('127.0.0.1','::1'):return self.send_json({'ok':False,'error':'local_only'},403)
            try:
                from java import jclass
                cls=('fr.fredbottaro.ultimateaudio.UsbExclusiveSession' if p.path.endswith('album-status') else 'fr.fredbottaro.ultimateaudio.UsbMusicFile')
                method=('albumFormats' if p.path.endswith('album-formats') else 'albumStatus')
                return self.send_json(json.loads(str(getattr(jclass(cls),method)(_android_audio_bridge_context_0815() if method=='albumFormats' else None)))) if method=='albumFormats' else self.send_json(json.loads(str(getattr(jclass(cls),method)())))
            except Exception as e:return self.send_json({'ok':False,'error':str(e)},500)
        if p.path=='/api/volume':return self.send_json(get_audio_volume())
        if p.path=='/api/diagnostic':
            try: local_ip=local_ip_for(STATE.get('renderer_ip') or STATE.get('source_ip') or STATE.get('ca_ip') or CA_IP_DEFAULT)
            except Exception: local_ip=''
            rr=STATE.get('upnp_selected_renderer') or {}
            renderer_ip=(rr.get('ip') if isinstance(rr,dict) else '') or STATE.get('renderer_ip','')
            stats=STATE.get('library_stats_cache') or {}
            tracks=stats.get('tracks') if isinstance(stats,dict) else None
            albums=stats.get('albums') if isinstance(stats,dict) else None
            library=(f"{tracks} pistes · {albums} albums" if tracks is not None and albums is not None else 'Statistiques non calculées')
            return self.send_json({'version':VERSION,'build':ANDROID_BUILD+' · Android / Python / Web UI','os':platform.system()+' '+platform.release(),'platform':platform.platform(),'python':platform.python_version(),'device':socket.gethostname(),'local_ip':local_ip,'source':STATE.get('active_source_name','CA1000T'),'renderer':STATE.get('renderer_name','Aucun Renderer sélectionné'),'renderer_ip':renderer_ip,'upnp':f"{len(STATE.get('upnp_servers',[]))} serveur(s) · {len(STATE.get('upnp_renderers',[]))} renderer(s)",'filters':len(load_filters()),'library':library})
        if p.path=='/api/filters':
            fs=load_filters();return self.send_json({'filters':fs,'message':('Aucun filtre actif.' if not fs else f"{len(fs)} filtre(s) actif(s) — appliqué(s) à la bibliothèque.")})
        if p.path=='/api/filter-metadata':
            try:return self.send_json(filter_metadata())
            except Exception as e:
                print('[Filtres] métadonnées impossibles:',repr(e));return self.send_json({'trackartists':[],'albumartists':[],'genres':[],'year_min':None,'year_max':None,'error':repr(e)},500)
        if p.path=='/api/ui-prefs':
            return self.send_json(load_ui_prefs())
        if p.path=='/api/art-proxy':
            q=urllib.parse.parse_qs(p.query);url=q.get('url',[''])[0]
            if not url:return self.send_error(400)
            try:
                # APK_047 — les pochettes Locale/SMB sont déjà servies par MP3F
                # sous /local-art/. Ne pas les renvoyer vers urllib : une URL
                # relative n'est pas un URL HTTP et faisait échouer l'Adaptatif.
                if url.startswith('/local-art/'):
                    key=url.rsplit('/',1)[-1];fp=STATE.get('local_art_files',{}).get(key,'')
                    data=Path(fp).read_bytes()
                    if len(data)>8*1024*1024:return self.send_error(413)
                    ctype='image/png' if data.startswith(b'\x89PNG') else ('image/webp' if data.startswith(b'RIFF') and b'WEBP' in data[:16] else 'image/jpeg')
                    return self.sendb(data,ctype)
                req=urllib.request.Request(url,headers={'User-Agent':'MP3F/'+VERSION})
                with urllib.request.urlopen(req,timeout=5) as r:
                    ctype=r.headers.get_content_type() or 'image/jpeg';data=r.read(8*1024*1024+1)
                if len(data)>8*1024*1024:return self.send_error(413)
                return self.sendb(data,ctype)
            except Exception as e:
                print('[Pochette adaptative] proxy impossible:',repr(e));return self.send_error(404)
        if p.path=='/api/upnp-devices':
            return self.send_json(upnp_snapshot())
        if p.path=='/api/local-library-status':
            return self.send_json(local_snapshot())
        # APK_025 : routes de statut dédiées utilisées par « Sésame ».
        # La 017 les interrogeait côté JavaScript mais ne les exposait pas côté serveur.
        if p.path=='/api/audio-engine':return self.send_json({'ok':True,'engine':STATE.get('audio_engine','android'),'audio_output':STATE.get('audio_output','android'),'source_type':STATE.get('source_type','')})
        if p.path=='/api/audio-output':return self.send_json({'output':STATE.get('audio_output','android'),'engine':'MediaPlayer / Android mixer' if STATE.get('audio_output')=='android' else 'UPnP renderer','bit_perfect':False})
        if p.path=='/api/usb/wav-status':
            if self.client_address[0] not in ('127.0.0.1','::1'):return self.send_json({'ok':False,'error':'local_only'},403)
            try:
                from java import jclass
                return self.send_json(json.loads(str(jclass('fr.fredbottaro.ultimateaudio.UsbMusicFile').status(_android_audio_bridge_context_0815()))))
            except Exception as e:return self.send_json({'ok':False,'error':str(e)},500)
        if p.path=='/api/usb/report-status':
            if self.client_address[0] not in ('127.0.0.1','::1'):return self.send_json({'ok':False,'error':'local_only'},403)
            try:
                from java import jclass
                storage=jclass('fr.fredbottaro.ultimateaudio.UsbReportStorage')
                return self.send_json(json.loads(str(storage.status(_android_audio_bridge_context_0815()))))
            except Exception as e:return self.send_json({'ok':False,'error':str(e)},500)
        if p.path=='/api/usb/devices':
            if self.client_address[0] not in ('127.0.0.1','::1'):
                return self.send_json({'ok':False,'error':'local_only'},403)
            try:
                from java import jclass
                bridge=jclass('fr.fredbottaro.ultimateaudio.UsbExclusiveSession')
                return self.send_json(json.loads(str(bridge.devices(_android_audio_bridge_context_0815()))))
            except Exception as e:return self.send_json({'ok':False,'error':str(e)},500)
        if p.path=='/api/usb/clock-session-probe':
            if self.client_address[0] not in ('127.0.0.1','::1'):
                return self.send_json({'ok':False,'error':'local_only'},403)
            try:
                from java import jclass
                bridge=jclass('fr.fredbottaro.ultimateaudio.UsbExclusiveSession')
                return self.send_json(json.loads(str(bridge.clockDiagnostics(_android_audio_bridge_context_0815()))))
            except Exception as e:return self.send_json({'ok':False,'error':str(e)},500)
        if p.path=='/api/usb/transport-probe':
            if self.client_address[0] not in ('127.0.0.1','::1'):
                return self.send_json({'ok':False,'error':'local_only'},403)
            try:
                from java import jclass
                bridge=jclass('fr.fredbottaro.ultimateaudio.UsbExclusiveSession')
                return self.send_json(json.loads(str(bridge.transportDiagnostics())))
            except Exception as e:return self.send_json({'ok':False,'error':str(e)},500)
        if p.path=='/api/usb/pcm24-integrity':
            if self.client_address[0] not in ('127.0.0.1','::1'):
                return self.send_json({'ok':False,'error':'local_only'},403)
            try:
                from java import jclass
                diagnostic=jclass('fr.fredbottaro.ultimateaudio.UsbPcm24Diagnostics')
                return self.send_json(json.loads(str(diagnostic.run())))
            except Exception as e:
                return self.send_json({'ok':False,'error':str(e),'bit_perfect_verified':False},500)
        if p.path=='/api/usb/pcm-probe':
            if self.client_address[0] not in ('127.0.0.1','::1'):
                return self.send_json({'ok':False,'error':'local_only'},403)
            try:
                from java import jclass
                probe=jclass('fr.fredbottaro.ultimateaudio.UsbPcmProbe')
                return self.send_json(json.loads(str(probe.inspect(_android_audio_bridge_context_0815()))))
            except Exception as e:return self.send_json({'ok':False,'error':str(e)},500)
        if p.path=='/usb-audio':return self.sendb(HTML_USB_0815.encode(),'text/html; charset=utf-8')
        if p.path=='/api/audio-diagnostics':
            result={'output':STATE.get('audio_output','android'),'bit_perfect_verified':False}
            try:
                bridge=_android_audio_bridge()
                result.update(json.loads(str(bridge.outputDiagnosticsJson())))
            except Exception as exc:
                result['error']=str(exc)
            return self.send_json(result)
        if p.path=='/api/local-status':
            return self.send_json(local_snapshot())
        if p.path=='/api/smb-status':
            return self.send_json(smb_snapshot())
        if p.path=='/api/smb-discovery':
            return self.send_json(smb_discovery_snapshot())
        if p.path=='/api/library-source':
            return self.send_json({'name':STATE.get('active_source_name','CA1000T'),'key':STATE.get('active_source_key',''),'generation':int(STATE.get('source_generation',0)),'selected':STATE.get('upnp_selected_server'),'type':STATE.get('source_type','upnp'),'local':local_snapshot(),'smb':smb_snapshot()})
        if p.path=='/api/library-refresh-status':
            return self.send_json({'refreshing':bool(STATE.get('library_refreshing')),'generation':int(STATE.get('library_refresh_generation',0)),'last_refresh':STATE.get('library_last_refresh',0),'last_full_refresh':STATE.get('library_last_full_refresh',0),'error':STATE.get('library_refresh_error',''),'system_update_id':STATE.get('library_update_id'),'stats_scanning':bool(STATE.get('library_stats_scanning')),'stats_progress':STATE.get('library_stats_progress',{}),'initial_scan_progress':STATE.get('initial_scan_progress',{}),'albumartist_enrich_running':bool(STATE.get('albumartist_enrich_running')),'albumartist_enrich_done':int(STATE.get('albumartist_enrich_done',0)),'albumartist_enrich_total':int(STATE.get('albumartist_enrich_total',0))})
        if p.path=='/api/library-visual-stats':
            return self.send_json(STATE.get('library_stats_cache') or {})
        if p.path=='/api/library-stats':
            q=urllib.parse.parse_qs(p.query);force=q.get('force',['0'])[0]=='1'
            try:return self.send_json(compute_library_stats(force))
            except Exception as e:
                print('[Bibliothèque] statistiques impossibles:',repr(e));return self.send_json({'ok':False,'error':repr(e)},500)
        if p.path=='/api/artists':
            q=urllib.parse.parse_qs(p.query);group=q.get('group',['albumartist'])[0];apply_filters=q.get('filters',['1'])[0]!='0'
            with STATE['library_lock']:
                base=get_artists(group);fs=load_filters() if apply_filters else [];rows=[]
                for x in base:
                    if not fs:rows.append({'id':x['id'],'title':x['title']});continue
                    try:albums=(get_albums_for_albumartist(x['title']) if group=='albumartist' else get_albums_for_artist(x['id']))
                    except Exception:albums=[]
                    if any(album_matches_filters(a,fs) for a in albums):rows.append({'id':x['id'],'title':x['title']})
            return self.send_json(rows)
        if p.path=='/api/artist-cover':
            q=urllib.parse.parse_qs(p.query);aid=q.get('id',[''])[0];mode=q.get('sort',['chrono'])[0]
            path=artist_thumb_path(aid,mode)
            if not (path.exists() and path.stat().st_size>0):path=download_artist_thumb(aid,mode)
            if path and path.exists():
                try:return self.sendb(path.read_bytes(),artist_thumb_type(path))
                except Exception as e:print('[Pochettes] lecture cache impossible:',repr(e))
            svg=b'<svg xmlns="http://www.w3.org/2000/svg" width="300" height="300"><rect width="100%" height="100%" fill="#17191d"/></svg>';return self.sendb(svg,'image/svg+xml')
        if p.path=='/api/albums':
            q=urllib.parse.parse_qs(p.query)
            try:
                with STATE['library_lock']:
                    rows=sorted_albums(q.get('artist_id',[''])[0],q.get('sort',['chrono'])[0]);fs=load_filters() if q.get('filters',['1'])[0]!='0' else []
                    if fs:rows=[a for a in rows if album_matches_filters(a,fs)]
                return self.send_json(rows)
            except Exception as e:
                print('[Albums API] erreur:',repr(e))
                return self.send_json({'ok':False,'error':repr(e)},500)
        if p.path=='/api/discography-tracks':
            # Read-only album consultation: never call load_album or change VIEW/STATE playback.
            q=urllib.parse.parse_qs(p.query);aid=q.get('id',[''])[0]
            if not aid:return self.send_json({'error':'Album manquant'},400)
            try:
                with STATE['library_lock']:
                    d=album_details(aid)
                    tracks=[{'title':it.get('title',''),'duration':item_duration_for_ui(it),
                             'disc':_num(it.get('disc'),1),'track':_num(it.get('track'),i+1)}
                            for i,it in enumerate(d.get('tracks',[]))]
                return self.send_json({'id':aid,'title':d.get('title',''),'artist':d.get('artist',''),
                                       'year':d.get('year',''),'tracks':tracks})
            except Exception as e:
                return self.send_json({'error':str(e)[:180]},500)
        if p.path=='/api/album-year':
            q=urllib.parse.parse_qs(p.query);aid=q.get('id',[''])[0]
            if not aid:return self.send_json({'year':''},400)
            try:
                d=album_details(aid)
                y=d.get('year',9999)
                try:y=int(y or 9999)
                except Exception:y=9999
                if y==9999:
                    dy=direct_album_year(aid,d)
                    y=int(dy) if str(dy).isdigit() else 9999
                return self.send_json({'year':'' if y==9999 else y})
            except Exception as e:
                print('[AlbumYear API] erreur:',repr(e));return self.send_json({'year':''})
        if p.path=='/api/all-albums':
            q=urllib.parse.parse_qs(p.query)
            with STATE['library_lock']:
                rows=all_albums(q.get('sort',['alpha'])[0]);fs=load_filters() if q.get('filters',['1'])[0]!='0' else []
                if fs:rows=[a for a in rows if album_matches_filters(a,fs)]
            return self.send_json(rows)
        if p.path=='/api/playlist':return self.send_json(playlist_snapshot())
        if p.path=='/api/playlist/context':return self.send_json(playlist_context_snapshot())
        if p.path=='/api/playlists':return self.send_json(saved_playlists_snapshot())
        if p.path=='/api/listening-stats':return self.send_json(listening_stats_snapshot())
        if p.path=='/api/album':
            tracks=[{'title':it['title'],'duration':item_duration_for_ui(it),'disc':_num(it.get('_display_disc',it.get('disc')),1),'track':_num(it.get('_display_track',it.get('track')),i+1),**item_tech_for_ui(it)} for i,it in enumerate(VIEW['items'])]
            return self.send_json({'album':VIEW['album_title'],'artist':VIEW['album_artist'],'year':VIEW.get('album_year',''),'art':VIEW['album_art'],'album_id':VIEW['album_id'],'mode':VIEW['mode'],'tracks':tracks})
        if p.path=='/api/lyrics/remote':
            # Opt-in: only the currently playing Renderer URL, never an arbitrary client URL.
            # Existing embedded FLAC tag reader; no external lyrics provider.
            try:
                import virtuoso_media_renderer
                remote=virtuoso_media_renderer.now_playing()
                uri=str((remote or {}).get('uri') or '').strip()
                if not remote or not uri.startswith(('http://','https://')):
                    return self.send_json({'lyrics':'','status':'unsupported','source':'none'})
                info={'url':uri,'title':remote.get('title',''),
                      'artist':remote.get('artist',''),'album':remote.get('album',''),
                      'mime':'audio/flac'}
                return self.send_json(get_embedded_lyrics(info))
            except Exception as e:
                return self.send_json({'lyrics':'','status':'error','error':str(e)[:180]},500)
        if p.path=='/api/lyrics':
            q=urllib.parse.parse_qs(p.query)
            scope=q.get('scope',['view'])[0]
            try:index=int(q.get('index',[0])[0])
            except:index=0

            items=STATE.get('items',[]) if scope=='playing' else VIEW.get('items',[])
            if not items:
                return self.send_json({'lyrics':'','source':'none','tag':'','status':'no_tracks'},404)
            index=max(0,min(len(items)-1,index))
            result=get_embedded_lyrics(items[index])
            return self.send_json({'index':index,'title':items[index].get('title',''),**result})
        if p.path=='/api/mode':return self.send_json({'mode':STATE['mode']})
        if p.path=='/api/vu-envelope':
            try:return self.send_json(vu_envelope_snapshot())
            except Exception as e:return self.send_json({'status':'error','ready':False,'error':repr(e)},500)
        if p.path=='/api/track-details':
            # À la demande seulement : ne pas alourdir /api/state (2 Hz).
            if not STATE.get('items') or STATE.get('stopped'):
                return self.send_json({'active':False,'track_tags':{}})
            gi=current_logical_index()
            if gi<0 or gi>=len(STATE['items']):
                return self.send_json({'active':False,'track_tags':{}})
            it=STATE['items'][gi]
            return self.send_json({'active':True,'track_tags':tags_for_ui(it),
                'file_size':_num(it.get('size'),0),'source_type':STATE.get('source_type',''),
                **tech_for_ui(gi)})
        if p.path=='/api/state':
            if STATE.get('audio_engine')=='virtuoso' and STATE.get('audio_output')=='android':
                import virtuoso_media_renderer
                if virtuoso_media_renderer.remote_usb_owned():
                    remote=virtuoso_media_renderer.now_playing()
                    if remote:return self.send_json(remote)
                return self.send_json(_usb_engine_snapshot())
            # A controller may be playing directly on this Android device.
            # In that case the remote track must be reflected in the WebView,
            # without modifying the user's selected music source or catalogue.
            try:
                import virtuoso_media_renderer
                remote=virtuoso_media_renderer.now_playing()
                if remote:
                    return self.send_json(remote)
            except Exception as e:
                print('[Virtuoso Renderer] état UI indisponible:',repr(e))
            # Queue v1 is authoritative: the controller's cached album/index is not.
            if STATE.get('vq_active_host') and STATE.get('audio_output')!='android':
                shared=_vq_controller_snapshot()
                if shared:return self.send_json(shared)
            ext=None if STATE.get('audio_output')=='android' else external_renderer_snapshot()
            if ext and (STATE.get('stopped') or not STATE.get('items') or renderer_taken_over(ext)):
                if renderer_taken_over(ext):relinquish_local_playback()
                return self.send_json({**ext,'gapless_prepare_state':STATE.get('gapless_prepare_state','idle'),'gapless_prepare_seconds':0,'gapless_prepare_error':STATE.get('gapless_prepare_error',''),**gapless_stitch_progress(),'gapless_cache_ready':bool(STATE.get('gapless_cache_ready')),'gapless_start_cached':bool(STATE.get('gapless_start_cached')),'smb_start_running':bool(STATE.get('smb_start_running')),'smb_start_index':STATE.get('smb_start_index'),'smb_start_error':STATE.get('smb_start_error','')})
            if not STATE['items']:
                return self.send_json({'index':0,'count':0,'title':'','artist':'','album':'','pos':0,'duration':0,'transport':'STOPPED','mode':STATE['mode'],'next_ready':False,'active':False,'renderer_name':('Cet appareil (Android)' if STATE.get('audio_output')=='android' else STATE.get('renderer_name','Aucun Renderer sélectionné')),'gapless_prepare_state':STATE.get('gapless_prepare_state','idle'),'gapless_prepare_seconds':max(0,time.time()-STATE.get('gapless_prepare_started',time.time())) if STATE.get('gapless_prepare_state')=='preparing' else 0,'gapless_prepare_error':STATE.get('gapless_prepare_error',''),**gapless_stitch_progress(),'gapless_cache_ready':bool(STATE.get('gapless_cache_ready')),'gapless_start_cached':bool(STATE.get('gapless_start_cached')),'smb_start_running':bool(STATE.get('smb_start_running')),'smb_start_index':STATE.get('smb_start_index'),'smb_start_error':STATE.get('smb_start_error','')})
            gi=current_logical_index();it=STATE['items'][gi]
            try:gi,tp,dur=logical_position()
            except Exception:tp=position_seconds() if STATE['mode']=='normal' else 0.0;dur=duration_for_ui(gi)
            nr=(gi+1<len(STATE['items'])) and (STATE['mode']=='normal' or next_ready(gi))
            _ls=listening_stats_for_item(it)
            return self.send_json({'index':gi,'count':len(STATE['items']),'title':it.get('title',''),'artist':it.get('artist',''),'albumartist':(it.get('albumartist','') or it.get('artist','')),'album':(it.get('album','') if STATE.get('album_id')=='__mp3f_playlist__' else (STATE.get('album_title') or it.get('album',''))),'album_id':STATE.get('album_id',''),'playlist_pid':(int(it.get('_playlist_id',0) or 0) if STATE.get('album_id')=='__mp3f_playlist__' else 0),'art':(it.get('art','') if STATE.get('album_id')=='__mp3f_playlist__' else STATE.get('album_art','')),'pos':tp,'duration':dur,'transport':('STOPPED' if STATE.get('stopped') else transport_state()),'mode':STATE['mode'],'next_ready':nr,'active':not STATE.get('stopped',False),'selected_index':STATE.get('selected_index'),'audio_output':STATE.get('audio_output','android'),'renderer_name':('Cet appareil (Android)' if STATE.get('audio_output')=='android' else STATE.get('renderer_name','Aucun Renderer sélectionné')),'play_count':_ls['play_count'],'last_played':_ls['last_played'],'gapless_prepare_state':STATE.get('gapless_prepare_state','idle'),'gapless_prepare_seconds':max(0,time.time()-STATE.get('gapless_prepare_started',time.time())) if STATE.get('gapless_prepare_state')=='preparing' else 0,'gapless_prepare_error':STATE.get('gapless_prepare_error',''),**gapless_stitch_progress(),'gapless_cache_ready':bool(STATE.get('gapless_cache_ready')),'gapless_start_cached':bool(STATE.get('gapless_start_cached')),**android_native_gapless_stats(),**tech_for_ui(gi)})
        if p.path=='/album.flac':
            q=urllib.parse.parse_qs(p.query);g=int(q.get('g',[0])[0]);sess=STATE.get('session')
            if not sess or sess.generation!=g:return self.send_error(410)
            self.send_response(200)
            self.send_header('Content-Type','audio/flac')
            self.send_header('Transfer-Encoding','chunked')
            self.send_header('Cache-Control','no-cache, no-store')
            self.end_headers();pos=0
            print(f"[HTTP stream] génération {g} ouverte en HTTP/1.1 — attente de la couture progressive")
            try:
                while True:
                    with sess.cv:
                        # Point essentiel de 3f : lorsque le renderer rattrape le
                        # fichier en croissance, la réponse HTTP reste OUVERTE.
                        # On attend les octets suivants au lieu de signaler une fin.
                        while sess.written<=pos and not sess.done:
                            sess.cv.wait(.25)
                        if sess.error or sess.cancelled:
                            self.close_connection=True
                            return
                        avail=sess.written;done=sess.done
                    if avail>pos:
                        take=min(256*1024,avail-pos)
                        with sess.path.open('rb') as f:
                            f.seek(pos);data=f.read(take)
                        if not data:
                            # Le compteur du producteur peut avoir devancé d'un
                            # instant la visibilité du fichier : ne jamais convertir
                            # cette micro-course en EOF côté renderer.
                            time.sleep(.02)
                            continue
                        self.wfile.write(('%X\r\n'%len(data)).encode())
                        self.wfile.write(data);self.wfile.write(b'\r\n');self.wfile.flush()
                        pos+=len(data);continue
                    if done:
                        self.wfile.write(b'0\r\n\r\n');self.wfile.flush()
                        print(f"[HTTP stream] génération {g} terminée proprement — {pos/1024/1024:.1f} MiB envoyés")
                        self.close_connection=True
                        return
            except (BrokenPipeError,ConnectionResetError,ConnectionAbortedError):
                print(f"[HTTP stream] génération {g} fermée par le renderer après {pos/1024/1024:.1f} MiB")
                self.close_connection=True
                return
        self.send_error(404)
    def do_POST(self):
        n=int(self.headers.get('Content-Length','0'));body={}
        if n:
            try:body=json.loads(self.rfile.read(n) or b'{}')
            except:body={}
        try:
            if self.path in ('/api/usb/wav-select','/api/usb/wav-play','/api/usb/wav-stop','/api/usb/album-select','/api/usb/album-play','/api/usb/album-play-48000','/api/usb/album-play-88200','/api/usb/album-play-96000','/api/usb/album-play-192000','/api/usb/album-play-pcm24-48000','/api/usb/album-play-pcm24-88200','/api/usb/album-play-pcm24-96000','/api/usb/album-play-pcm24-192000','/api/usb/album-stop'):
                if self.client_address[0] not in ('127.0.0.1','::1'):return self.send_json({'ok':False,'error':'local_only'},403)
                try:
                    from java import jclass
                    ctx=_android_audio_bridge_context_0815()
                    if self.path=='/api/usb/album-select':
                        jclass('fr.fredbottaro.ultimateaudio.UsbMusicFile').chooseAlbum()
                        return self.send_json({'ok':True,'message':'Choisis le dossier contenant les FLAC/WAV 16/44,1.'})
                    if self.path in ('/api/usb/album-play-pcm24-48000','/api/usb/album-play-pcm24-88200','/api/usb/album-play-pcm24-96000','/api/usb/album-play-pcm24-192000'):
                        method={'/api/usb/album-play-pcm24-48000':'startAlbum24_48','/api/usb/album-play-pcm24-88200':'startAlbum24_88','/api/usb/album-play-pcm24-96000':'startAlbum24_96','/api/usb/album-play-pcm24-192000':'startAlbum24_192'}[self.path]
                        result=json.loads(str(getattr(jclass('fr.fredbottaro.ultimateaudio.UsbExclusiveSession'),method)(ctx)))
                        return self.send_json(result,200 if result.get('ok') else 400)
                    if self.path in ('/api/usb/album-play-88200','/api/usb/album-play-96000','/api/usb/album-play-192000'):
                        method={'/api/usb/album-play-88200':'startAlbum88','/api/usb/album-play-96000':'startAlbum96','/api/usb/album-play-192000':'startAlbum192'}[self.path]
                        result=json.loads(str(getattr(jclass('fr.fredbottaro.ultimateaudio.UsbExclusiveSession'),method)(ctx)))
                        return self.send_json(result,200 if result.get('ok') else 400)
                    if self.path=='/api/usb/album-play-48000':
                        result=json.loads(str(jclass('fr.fredbottaro.ultimateaudio.UsbExclusiveSession').startAlbum48(ctx)))
                        return self.send_json(result,200 if result.get('ok') else 400)
                    if self.path=='/api/usb/album-play':
                        result=json.loads(str(jclass('fr.fredbottaro.ultimateaudio.UsbExclusiveSession').startAlbum(ctx)))
                        return self.send_json(result,200 if result.get('ok') else 400)
                    if self.path=='/api/usb/album-stop':
                        jclass('fr.fredbottaro.ultimateaudio.UsbExclusiveSession').stopAlbum()
                        return self.send_json({'ok':True,'message':'Arrêt demandé'})
                    if self.path=='/api/usb/wav-select':
                        jclass('fr.fredbottaro.ultimateaudio.UsbMusicFile').choose()
                        return self.send_json({'ok':True,'message':'Sélectionne un FLAC ou WAV stéréo à 44,1 kHz'})
                    if self.path=='/api/usb/wav-stop':
                        jclass('fr.fredbottaro.ultimateaudio.UsbExclusiveSession').stopMusic834()
                        return self.send_json({'ok':True,'message':'Arrêt demandé'})
                    result=json.loads(str(jclass('fr.fredbottaro.ultimateaudio.UsbExclusiveSession').testMusic834(ctx)))
                    return self.send_json(result,200 if result.get('ok') else 400)
                except Exception as e:return self.send_json({'ok':False,'error':str(e)},500)
            if self.path in ('/api/usb/report-save','/api/usb/report-folder'):
                if self.client_address[0] not in ('127.0.0.1','::1'):return self.send_json({'ok':False,'error':'local_only'},403)
                try:
                    from java import jclass
                    bridge=jclass('fr.fredbottaro.ultimateaudio.UsbReportStorage')
                    ctx=_android_audio_bridge_context_0815()
                    if self.path=='/api/usb/report-folder':
                        bridge.choose()
                        return self.send_json({'ok':True,'message':'Sélectionne le dossier Music/Support dans Android.'})
                    content=str(body.get('text') or '')
                    if len(content)>500000:return self.send_json({'ok':False,'error':'report_too_large'},413)
                    result=json.loads(str(bridge.save(ctx,content)))
                    return self.send_json(result,200 if result.get('ok') else 400)
                except Exception as e:return self.send_json({'ok':False,'error':str(e)},500)
            if self.path in ('/api/usb/request-permission','/api/usb/claim','/api/usb/release','/api/usb/clock-set-44100','/api/usb/tone-test-833'):
                if self.client_address[0] not in ('127.0.0.1','::1'):
                    return self.send_json({'ok':False,'error':'local_only'},403)
                try:
                    from java import jclass
                    ctx=_android_audio_bridge_context_0815()
                    name=str(body.get('device_name') or '')
                    if self.path=='/api/usb/tone-test-833':
                        bridge=jclass('fr.fredbottaro.ultimateaudio.UsbExclusiveSession')
                        data=json.loads(str(bridge.testTone833(ctx)))
                        return self.send_json(data,200 if data.get('ok') else 400)
                    if self.path=='/api/usb/clock-set-44100':
                        bridge=jclass('fr.fredbottaro.ultimateaudio.UsbExclusiveSession')
                        data=json.loads(str(bridge.setClock44100(ctx)))
                        return self.send_json(data,200 if data.get('ok') else 400)
                    if self.path=='/api/usb/release':
                        bridge=jclass('fr.fredbottaro.ultimateaudio.UsbExclusiveSession')
                        return self.send_json(json.loads(str(bridge.release())))
                    if not name:return self.send_json({'ok':False,'error':'device_name_required'},400)
                    if self.path=='/api/usb/claim':
                        bridge=jclass('fr.fredbottaro.ultimateaudio.UsbExclusiveSession')
                        return self.send_json(json.loads(str(bridge.claim(ctx,name))))
                    bridge=jclass('fr.fredbottaro.ultimateaudio.UsbPermissionBridge')
                    return self.send_json(json.loads(str(bridge.requestByName(ctx,name))))
                except Exception as e:return self.send_json({'ok':False,'error':str(e)},500)
            if self.path=='/api/vq-revoke':
                import virtuoso_media_renderer as vq_renderer
                vq_renderer.revoke_controller(str(body.get('device_id') or ''))
                return self.send_json({'ok':True,'devices':vq_renderer.authorized_devices()})
            if self.path=='/api/upnp-scan':
                ok=scan_upnp_devices();return self.send_json({'ok':ok,**upnp_snapshot()},200 if ok else 500)
            if self.path=='/api/upnp-select':
                kind=body.get('kind','');ident=body.get('ident','')
                if kind not in ('server','renderer') or not ident:return self.send_json({'ok':False,'error':'bad_request'},400)
                d=_upnp_select(kind,ident)
                if not d:return self.send_json({'ok':False,'error':'device_not_found'},404)
                return self.send_json({'ok':True,'selected':d,**upnp_snapshot()})
            if self.path=='/api/volume':
                try:return self.send_json(set_audio_volume(body.get('value',0)))
                except Exception as e:return self.send_json({'error':str(e)},400)
            if self.path=='/api/audio-engine':
                if self.client_address[0] not in ('127.0.0.1','::1'):
                    return self.send_json({'ok':False,'error':'local_only'},403)
                try:return self.send_json(choose_audio_engine(str(body.get('engine',''))))
                except (ValueError,RuntimeError) as err:return self.send_json({'ok':False,'error':str(err)},409)
            if self.path=='/api/audio-output':
                choose_audio_output(str(body.get('output','')))
                return self.send_json({'ok':True,'output':STATE['audio_output']})
            if self.path=='/api/local-server':return self.send_json(set_local_server(bool(body.get('enabled'))))
            if self.path=='/api/local-sharing':return self.send_json(update_local_sharing(str(body.get('uri','')),str(body.get('field','')),bool(body.get('value'))))
            if self.path=='/api/local-remove':return self.send_json(remove_local_library(str(body.get('uri',''))))
            if self.path=='/api/local-select':
                select_local_library(str(body.get('uri','')))
                return self.send_json({'ok':True,**upnp_snapshot()})
            if self.path=='/api/source-reactivate':
                typ=str(body.get('type','')).strip().lower()
                try:
                    if typ=='local': ok=reactivate_last_local_library()
                    elif typ=='smb': ok=reactivate_last_smb_library()
                    else: return self.send_json({'ok':False,'error':'bad_source_type'},400)
                    if not ok:return self.send_json({'ok':False,'error':'no_saved_source'},404)
                    return self.send_json({'ok':True,**upnp_snapshot()})
                except Exception as e:
                    return self.send_json({'ok':False,'error':repr(e)},500)
            if self.path=='/api/smb-discover':
                if not STATE.get('smb_discovery_running'):
                    threading.Thread(target=_discover_smb_worker,name='mp3f-smb-discovery',daemon=True).start()
                return self.send_json({'ok':True,**smb_discovery_snapshot()})
            if self.path=='/api/smb-config':
                server=str(body.get('server','')).strip();share=str(body.get('share','')).strip()
                if not server or not share:return self.send_json({'ok':False,'error':'server_share_required'},400)
                try:
                    set_smb_library(server,share,str(body.get('folder','')).strip(),str(body.get('domain','')).strip(),str(body.get('user','')).strip(),str(body.get('password','')),str(body.get('name','')).strip())
                    return self.send_json({'ok':True,**upnp_snapshot()})
                except Exception as e:
                    return self.send_json({'ok':False,'error':repr(e)},500)
            if self.path=='/api/load-album':
                with STATE['library_lock']:
                    load_album(body.get('id',''))
                return self.send_json({'ok':True})
            if self.path=='/api/playlist/add':
                pid=playlist_add_from_view(int(body.get('index',0)))
                return self.send_json({'ok':True,'pid':pid,'count':len(PLAYLIST)})
            if self.path=='/api/playlist/remove':
                try:
                    ok=playlist_remove(int(body.get('pid',0)))
                    return self.send_json({'ok':ok,'count':len(PLAYLIST)})
                except Exception as e:
                    return self.send_json({'ok':False,'error':str(e)},409)
            if self.path=='/api/playlist/reorder':
                try:
                    playlist_reorder(body.get('order',[]))
                    return self.send_json({'ok':True,'count':len(PLAYLIST)})
                except Exception as e:
                    return self.send_json({'ok':False,'error':str(e)},409)
            if self.path=='/api/playlist/clear':
                if _playlist_gapless_locked():
                    return self.send_json({'ok':False,'error':'Gapless ou ordre de lecture ? Il faut choisir bébé !'},409)
                with PLAYLIST_LOCK:
                    PLAYLIST.clear();PLAYLIST_CONTEXT.update({'id':'','name':'','dirty':False})
                _sync_active_normal_playlist_queue()
                return self.send_json({'ok':True,'count':0,'context':playlist_context_snapshot()})
            if self.path=='/api/playlist/save':
                try:return self.send_json({'ok':True,'context':save_current_playlist(body.get('name'))})
                except Exception as e:return self.send_json({'ok':False,'error':str(e)},409)
            if self.path=='/api/playlist/load':
                try:return self.send_json({'ok':True,'context':load_saved_playlist(body.get('id',''))})
                except Exception as e:return self.send_json({'ok':False,'error':str(e)},409)
            if self.path=='/api/playlist/delete-saved':
                try:return self.send_json({'ok':delete_saved_playlist(body.get('id',''))})
                except Exception as e:return self.send_json({'ok':False,'error':str(e)},409)
            if self.path=='/api/playlist/rename':
                try:return self.send_json({'ok':rename_saved_playlist(body.get('id',''),body.get('name',''))})
                except Exception as e:return self.send_json({'ok':False,'error':str(e)},409)
            if self.path=='/api/playlist/play':
                activate_playlist_for_playback(int(body.get('index',0)),body.get('mode','normal'))
                return self.send_json({'ok':True,'count':len(PLAYLIST),'mode':('gapless' if body.get('mode')=='gapless' else 'normal')})
            if self.path=='/api/mode':
                mode=body.get('mode','normal')
                if VIEW.get('loaded'):
                    VIEW['mode']=mode
                    save_mode(VIEW.get('album_id',''),mode)
                    if VIEW.get('album_id')==STATE.get('album_id'): STATE['mode']=mode
                else: set_mode(mode)
                return self.send_json({'ok':True,'mode':mode})
            if self.path=='/api/refresh-library':
                if STATE.get('source_type')=='smb':
                    if not STATE.get('smb_scan_running') and STATE.get('smb_server') and STATE.get('smb_share'):
                        threading.Thread(target=_scan_smb_worker,args=(STATE.get('smb_server'),STATE.get('smb_share'),STATE.get('smb_folder',''),STATE.get('smb_name') or 'Bibliothèque SMB'),name='mp3f-smb-rescan',daemon=True).start()
                    STATE['library_last_full_refresh']=time.time();STATE['library_stats_cache']=None
                    return self.send_json({'ok':True,'smb_scan':True,'last_full_refresh':STATE['library_last_full_refresh']})
                if STATE.get('source_type')=='local':
                    if STATE.get('local_scan_running'):
                        STATE['local_rescan_pending']=True
                    elif STATE.get('local_tree_uri'):
                        threading.Thread(target=_scan_local_worker,args=(STATE.get('local_tree_uri'),STATE.get('local_tree_name') or 'Bibliothèque locale'),name='mp3f-local-rescan',daemon=True).start()
                    STATE['library_last_full_refresh']=time.time();STATE['library_stats_cache']=None
                    return self.send_json({'ok':True,'local_scan':True,'rescan_pending':bool(STATE.get('local_rescan_pending')),'last_full_refresh':STATE['library_last_full_refresh']})
                # APK_042 : le pull-to-refresh demande un rafraîchissement incrémental
                # réellement asynchrone. La bibliothèque actuelle reste disponible
                # pendant le scan ; seules les nouveautés sont publiées à la fin.
                if isinstance(body,dict) and body.get('incremental'):
                    if not STATE.get('library_refreshing'):
                        threading.Thread(target=incremental_refresh_library,name='mp3f-pull-refresh',daemon=True).start()
                    return self.send_json({'ok':True,'background_refresh':True})
                with STATE['library_lock']:
                    refresh_library_cache()
                    try: STATE['library_update_id']=get_system_update_id()
                    except Exception: pass
                    STATE['library_last_full_refresh']=time.time();STATE['library_stats_cache']=None
                return self.send_json({'ok':True,'last_full_refresh':STATE['library_last_full_refresh']})
            if self.path=='/api/filters':
                rows=body.get('filters',[]) if isinstance(body,dict) else []
                FILTER_PREFS_FILE.parent.mkdir(parents=True,exist_ok=True)
                FILTER_PREFS_FILE.write_text(json.dumps({'filters':rows},ensure_ascii=False,indent=2),encoding='utf-8')
                clean=load_filters();save_filters(clean)
                return self.send_json({'ok':True,'filters':clean,'message':('Aucun filtre actif.' if not clean else f"{len(clean)} filtre(s) actif(s) — appliqué(s) à la bibliothèque.")})
            if self.path=='/api/ui-prefs':
                p=load_ui_prefs()
                for k in ('background','accent','nav_bg','nav_panel','nav_accent','player_bg','player_panel','player_accent','adaptive','dev_orientation','artist_grouping','artist_view_mode','album_view_mode'):
                    if k in body:p[k]=body[k]
                save_ui_prefs(p)
                return self.send_json({'ok':True,**p})
            if self.path=='/api/renderer-local-jump':
                if self.client_address[0] not in ('127.0.0.1','::1'):
                    return self.send_json({'ok':False,'error':'local_only'},403)
                try:
                    import virtuoso_media_renderer
                    return self.send_json(virtuoso_media_renderer.local_queue_jump(body.get('index')))
                except (ImportError, RuntimeError, ValueError) as exc:
                    return self.send_json({'ok':False,'error':str(exc)},409)
            if self.path=='/api/show-playing':
                if not STATE.get('items'): return self.send_json({'ok':False,'error':'nothing_playing'},404)
                VIEW['album_id']=STATE.get('album_id','');VIEW['items']=list(STATE['items']);
                if STATE.get('album_id')=='__mp3f_playlist__' and STATE.get('items'):
                    try: _gi=logical_position()[0]
                    except Exception: _gi=max(0,min(int(STATE.get('selected_index') or 0),len(STATE['items'])-1))
                    _it=STATE['items'][max(0,min(_gi,len(STATE['items'])-1))]
                    VIEW['album_title']=_it.get('album','') or 'Playlist';VIEW['album_artist']=_it.get('artist','') or _it.get('albumartist','') or '';VIEW['album_art']=_it.get('art','') or '';VIEW['album_year']=_it.get('date','') or ''
                else:
                    VIEW['album_title']=STATE.get('album_title','');VIEW['album_artist']=STATE.get('album_artist','');VIEW['album_art']=STATE.get('album_art','');VIEW['album_year']=STATE.get('album_year','')
                VIEW['mode']=STATE.get('mode','normal');VIEW['loaded']=True
                return self.send_json({'ok':True})
            if self.path in ('/api/nav','/api/seek','/api/playpause','/api/stop'):
                try:
                    import virtuoso_media_renderer
                    if (STATE.get('audio_engine')=='virtuoso' and STATE.get('audio_output')=='android'
                            and not virtuoso_media_renderer.remote_usb_owned()):
                        raise ImportError('USB local : ne pas router vers MediaRenderer')
                    if virtuoso_media_renderer.now_playing():
                        op={'/api/nav':'nav','/api/seek':'seek','/api/playpause':'playpause','/api/stop':'stop'}[self.path]
                        try:
                            return self.send_json(virtuoso_media_renderer.local_control(op,body.get('delta') if op=='nav' else body.get('seconds')))
                        except RuntimeError as err:
                            return self.send_json({'ok':False,'error':str(err)},409)
                except ImportError:
                    pass
            if self.path=='/api/start':
                if STATE.get('audio_engine')=='virtuoso' and self.client_address[0] not in ('127.0.0.1','::1'):
                    return self.send_json({'ok':False,'error':'local_only'},403)
                _sr=start_track(int(body.get('index',0))) or {}
                return self.send_json({'ok':True,'cached':bool(STATE.get('gapless_start_cached')),**_sr})
            if self.path=='/api/nav':navigate(int(body.get('delta',0)));return self.send_json({'ok':True})
            if self.path=='/api/seek':
                if STATE.get('audio_engine')=='virtuoso' and STATE.get('audio_output')=='android':
                    return self.send_json({'ok':False,'error':'Déplacement USB natif : fonctionnalité en préparation'},409)
                if STATE.get('mode')=='gapless':
                    return self.send_json({'ok':False,'error':'Seek ou Gapless ? Il faut choisir…'},409)
                r=seek_current(float(body.get('seconds',0)))
                return self.send_json({'ok':True,**r})
            if self.path=='/api/listen-now':
                idx=listen_now_normal()
                return self.send_json({'ok':True,'index':idx,'cache_continues':True})
            if self.path=='/api/playpause':playpause_ca();return self.send_json({'ok':True})
            if self.path=='/api/stop':hard_stop();return self.send_json({'ok':True})
            if self.path=='/api/purge-playback':
                hard_stop()
                STATE['expected_renderer_uri']=''
                STATE['external_takeover']=False
                return self.send_json({'ok':True,'purged':True})
        except RuntimeError as e:
            print('[ERREUR]',repr(e))
            if str(e)=='NEXT_NOT_READY':return self.send_json({'ok':False,'error':'next_not_ready'},409)
            if str(e)=='smb_track_not_available':return self.send_json({'ok':False,'error':'smb_track_not_available'},409)
            return self.send_json({'ok':False,'error':str(e)},500)
        except Exception as e:
            print('[ERREUR]',repr(e))
            return self.send_json({'ok':False,'error':repr(e)},500)
        self.send_error(404)

FREDPLAYER_PORT=8765

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--ca-ip',default=CA_IP_DEFAULT);ap.add_argument('--resume-ahead',type=float,default=120);ap.add_argument('--initial-buffer-mib',type=float,default=8);ap.add_argument('--nav-buffer-mib',type=float,default=4)
    a=ap.parse_args();STATE['ca_ip']=a.ca_ip;STATE['source_ip']=a.ca_ip;STATE['renderer_ip']=a.ca_ip;STATE['active_source_key']='ca1000t:'+a.ca_ip;STATE['active_source_name']='CA1000T';STATE['resume_ahead']=a.resume_ahead;STATE['initial_buffer_mib']=a.initial_buffer_mib;STATE['nav_buffer_mib']=a.nav_buffer_mib
    STATE['renderer_name']=discover_renderer_name(a.ca_ip)
    print(f"[Renderer] {STATE['renderer_name']} ({a.ca_ip})")
    STATE['artist_cover_cache']=load_artist_cover_cache();active_artist_thumb_dir().mkdir(parents=True,exist_ok=True)
    _listening_stats_load()
    load_library_index()
    try:
        server=http.server.ThreadingHTTPServer(('0.0.0.0',FREDPLAYER_PORT),Handler)
    except OSError as e:
        print(f"[ERREUR] Impossible de démarrer FredPlayer sur le port {FREDPLAYER_PORT}.")
        print(f"[ERREUR] Port probablement déjà utilisé : {e}")
        print("[ERREUR] Ferme l'autre instance de FredPlayer ou l'application concernée, puis relance.")
        raise SystemExit(1)
    STATE['port']=FREDPLAYER_PORT
    threading.Thread(target=server.serve_forever,daemon=True).start()
    # APK_025 : reprendre automatiquement la source locale/SMB active de la
    # session précédente. Pour SMB, le cache s'affiche tout de suite puis un
    # rescan réseau est lancé en arrière-plan par restore_smb_library_selection().
    restore_upnp_selection()
    try: restore_persisted_library_selection()
    except Exception as e: print('[Bibliothèque] restauration impossible:',repr(e))
    threading.Thread(target=rolling_prefetch_monitor,daemon=True).start()
    threading.Thread(target=listening_stats_monitor,name='mp3f-listening-stats',daemon=True).start()
    threading.Thread(target=library_background_monitor,daemon=True).start()
    threading.Thread(target=scan_upnp_devices,daemon=True).start()
    ui=f"http://{local_ip_for(a.ca_ip)}:{STATE['port']}/";print(f'\nFredPlayer {VERSION}');print('[UI]',ui);print('Navigation entièrement dans le navigateur.')
    input('\nEntrée pour quitter...\n');STATE['running']=False;sess=STATE.get('session')
    if sess:sess.cancel()
    STATE['normal_generation']+=1;hard_stop();server.shutdown()
    # Le cache Gapless est volontairement persistant entre les sessions.
    # Les flux /tmp restent gérés séparément par les sessions de lecture.

if __name__=='__main__':main()
