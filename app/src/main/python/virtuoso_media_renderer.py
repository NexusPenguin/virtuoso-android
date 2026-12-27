"""Experimental UPnP AV MediaRenderer for Virtuoso Android.

Independent of the MediaServer; external controller commands use AndroidAudioBridge.
The renderer also supports a controller-provided next URI when available.
"""
import html
import json
import hmac
import hashlib
import secrets
from pathlib import Path
from virtuoso_queue_protocol import QueueState, QueueError, PairingRegistry
import http.server
import socket
import struct
import threading
import time
import urllib.parse
import xml.etree.ElementTree as ET

# 0.868: UI snapshot of the native USB queue. Independent from MediaPlayer.
_USB_DISPLAY_TRACKS=[]
_USB_DISPLAY_LOCK=threading.RLock()

def _usb_display_status():
    try:
        from java import jclass
        engine=jclass('fr.fredbottaro.ultimateaudio.UsbExclusiveSession')
        status=json.loads(str(engine.libraryQueueStatus()))
        with _USB_DISPLAY_LOCK:
            tracks=[dict(t) for t in _USB_DISPLAY_TRACKS]
        if not tracks or not status.get('running'):
            return None
        idx=max(0,min(int(status.get('index',0)),len(tracks)-1))
        track=tracks[idx]
        playing=status.get('message')=='PLAYING'
        return dict(track,active=True,external_renderer=True,usb_native=True,
            transport=('PAUSED_PLAYBACK' if status.get('paused') else 'PLAYING' if playing else 'TRANSITIONING'),
            pos=float(status.get('pos') or 0) if playing or status.get('paused') else 0,
            duration=float(track.get('duration') or 0),index=idx,count=len(tracks),
            next_ready=(idx+1<len(tracks)),mode='normal',
            album_id='__virtuoso_usb_upnp__',renderer_name='Virtuoso USB natif')
    except Exception as exc:
        print('[Virtuoso USB affichage]',repr(exc))
        return None

def _duration_seconds(raw):
    try:
        parts=str(raw or '').split(':')
        if len(parts)>3 or not parts:return 0
        total=0.0
        for segment in parts:total=total*60+float(segment)
        return total
    except (TypeError,ValueError):return 0

PORT=9200
from virtuoso_device_identity import device_uuid
UUID=device_uuid('renderer')
UDN='uuid:'+UUID
DEV='urn:schemas-upnp-org:device:MediaRenderer:1'
AV='urn:schemas-upnp-org:service:AVTransport:1'
RC='urn:schemas-upnp-org:service:RenderingControl:1'
CM='urn:schemas-upnp-org:service:ConnectionManager:1'
LOCK=threading.RLock()
_RUNNING=False
_HTTP=None
_BRIDGE=None
# The Renderer owns its USB transport independently from local catalogue playback.
_USB_SELECTED=lambda:False
_USB_ENGINE=None
_USB_TAKEOVER=lambda:None
_USB_REMOTE=False
_USB_FULL_QUEUE=False
_URI=''
_META=''
_NEXT_URI=''
_NEXT_META=''
_MUTED_PREVIOUS=50
_QUEUE=QueueState()
_PAIRS=PairingRegistry()
_QUEUE_ACTIVE=False
_QUEUE_END_HANDLED=False
_PAIRS_FILE=Path.home()/'.fredplayer'/'virtuoso_authorized_devices_v1.json'

def _pairs_load():
    try:
        data=json.loads(_PAIRS_FILE.read_text())
        with _PAIRS.lock:
            _PAIRS._allowed={str(x['id']):(str(x['name']),bytes.fromhex(x['hash'])) for x in data if len(bytes.fromhex(x['hash']))==32}
    except (OSError,ValueError,KeyError,TypeError):pass

def _pairs_save():
    _PAIRS_FILE.parent.mkdir(parents=True,exist_ok=True)
    with _PAIRS.lock:
        data=[{'id':did,'name':v[0],'hash':v[1].hex()} for did,v in _PAIRS._allowed.items()]
    tmp=_PAIRS_FILE.with_suffix('.tmp')
    tmp.write_text(json.dumps(data))
    tmp.replace(_PAIRS_FILE)

def authorized_devices():return _PAIRS.allowed_devices()
def revoke_controller(device_id):
    _PAIRS.revoke(device_id)
    _pairs_save()

def _ip():
    s=socket.socket(socket.AF_INET,socket.SOCK_DGRAM)
    try:
        s.connect(('192.0.2.1',80));return s.getsockname()[0]
    except OSError:return '127.0.0.1'
    finally:s.close()

def _base():return 'http://%s:%s'%(_ip(),PORT)

def _bridge():
    if _BRIDGE is None:raise RuntimeError('Pont de lecture Android absent')
    return _BRIDGE

def configure_usb_transport(selected, engine, takeover):
    global _USB_SELECTED,_USB_ENGINE,_USB_TAKEOVER
    _USB_SELECTED=selected
    _USB_ENGINE=engine
    _USB_TAKEOVER=takeover


def remote_usb_owned():
    with LOCK:return _USB_REMOTE


def forget_remote_usb():
    # Local player is taking ownership of the same DAC. Never leave remote
    # metadata or auto-next attached to the new local USB session.
    global _USB_REMOTE,_USB_FULL_QUEUE,_QUEUE_ACTIVE,_URI,_META,_NEXT_URI,_NEXT_META
    with LOCK:
        if _USB_REMOTE:
            _USB_REMOTE=False; _USB_FULL_QUEUE=False; _QUEUE_ACTIVE=False
            _URI=_META=_NEXT_URI=_NEXT_META=''


def _native_status():
    status=json.loads(str(_USB_ENGINE().libraryQueueStatus()))
    if not status.get('ok'):
        raise RuntimeError(status.get('error') or 'État BitPerfect indisponible')
    return status


def _sync_native_queue(status):
    global _URI,_META,_NEXT_URI,_NEXT_META
    if not _USB_FULL_QUEUE or not _QUEUE_ACTIVE:
        return
    q=_QUEUE.snapshot()
    idx=int(status.get('index',-1))
    if not 0<=idx<q['count']:
        return
    with _QUEUE.lock:
        if _QUEUE.index!=idx:
            _QUEUE.index=idx; _QUEUE.revision+=1
    song=q['tracks'][idx]
    _URI=song['uri']; _META=song.get('metadata','')
    nxt=q['tracks'][idx+1] if idx+1<q['count'] else {}
    _NEXT_URI=nxt.get('uri',''); _NEXT_META=nxt.get('metadata','')


def _state():
    with LOCK:
        if not _USB_REMOTE:
            return json.loads(str(_bridge().statusJson()))
        status=_native_status()
        _sync_native_queue(status)
        running=bool(status.get('running'))
        message=status.get('message','')
        state=('PAUSED_PLAYBACK' if status.get('paused') else
               'PLAYING' if message=='PLAYING' else 'TRANSITIONING') if running else 'STOPPED'
        q=_QUEUE.snapshot()
        track=q['tracks'][q['index']] if _USB_FULL_QUEUE and 0<=q['index']<q['count'] else {'metadata':_META}
        duration=float(_queue_display_track(track).get('duration') or 0)
        return {'state':state,'position_ms':int(float(status.get('pos') or 0)*1000) if state in ('PLAYING','PAUSED_PLAYBACK') else 0,
                'duration_ms':int(duration*1000),'completed':not running and message=='File terminée' and not status.get('error'),
                'error':status.get('error',''),'native_rate_hz':status.get('rate_hz'),
                'native_bits':status.get('bits'),'usb_message':message}


def _stop_transport():
    global _USB_REMOTE,_USB_FULL_QUEUE
    if _USB_REMOTE:
        _USB_ENGINE().stopLibraryQueue()
        _USB_REMOTE=False; _USB_FULL_QUEUE=False
    _bridge().stop()


def _start_transport(uri, tracks=None, index=0):
    global _USB_REMOTE,_USB_FULL_QUEUE
    if not _USB_SELECTED():
        if _USB_REMOTE:
            _stop_transport()
        _bridge().play(uri)
        return
    # No Android fallback if USB is selected, including errors or missing DAC.
    # This calls the existing USB library engine, not another audio decoder.
    entries=[{'uri':t['uri'],'title':t.get('title') or 'Piste réseau'} for t in (tracks or [{'uri':uri,'title':_track_metadata().get('title')}])]
    for item in entries:
        parsed=urllib.parse.urlsplit(item['uri'])
        if parsed.scheme not in ('http','https') or not parsed.netloc:
            raise RuntimeError('BitPerfect distant : ressource HTTP(S) FLAC requise')
        if parsed.path.endswith('/album.flac') and 'g' in urllib.parse.parse_qs(parsed.query):
            raise RuntimeError('BitPerfect distant : Stitch progressif non pris en charge dans cette étape')
    _USB_TAKEOVER()
    _bridge().stop()
    engine=_USB_ENGINE()
    _USB_REMOTE=False; _USB_FULL_QUEUE=False
    if _native_status().get('running'):
        engine.stopLibraryQueue()
        deadline=time.monotonic()+8
        while _native_status().get('running') and time.monotonic()<deadline:
            time.sleep(.05)
        if _native_status().get('running'):
            raise RuntimeError('Le DAC termine encore la lecture précédente')
    ctx=_bridge().getContext()
    if ctx is None:
        raise RuntimeError('Contexte Android indisponible')
    started=json.loads(str(engine.startLibraryQueue(ctx,json.dumps(entries,ensure_ascii=False),index)))
    if not started.get('ok') or not started.get('running'):
        raise RuntimeError(started.get('error') or 'Démarrage BitPerfect refusé')
    with _USB_DISPLAY_LOCK:
        _USB_DISPLAY_TRACKS.clear()
    _USB_REMOTE=True; _USB_FULL_QUEUE=tracks is not None


def _pause_transport():
    if _USB_REMOTE:
        result=json.loads(str(_USB_ENGINE().pauseResumeLibraryQueue()))
        if not result.get('ok'):
            raise RuntimeError(result.get('error') or 'Pause BitPerfect refusée')
    else:
        _bridge().pauseResume()


def _seek_transport(ms):
    if _USB_REMOTE or _USB_SELECTED():
        raise RuntimeError('Déplacement temporel BitPerfect non disponible')
    _bridge().seek(ms)

def _hms(ms):
    n=max(0,int(float(ms or 0)//1000));return f'{n//3600:02}:{(n//60)%60:02}:{n%60:02}'

def _seconds(t):
    parts=str(t).split(':')
    if len(parts)!=3:raise ValueError('REL_TIME requis')
    h,m,s=map(int,parts);return 3600*h+60*m+s

def _xml(s):return html.escape(str(s),quote=True)

def _device():
    services=''.join(f'<service><serviceType>{typ}</serviceType><serviceId>urn:upnp-org:serviceId:{name}</serviceId><SCPDURL>/{name}.xml</SCPDURL><controlURL>/{name}/control</controlURL><eventSubURL>/{name}/event</eventSubURL></service>' for name,typ in [('AVTransport',AV),('RenderingControl',RC),('ConnectionManager',CM)])
    return f'<?xml version="1.0"?><root xmlns="urn:schemas-upnp-org:device-1-0"><specVersion><major>1</major><minor>0</minor></specVersion><URLBase>{_base()}/</URLBase><device><deviceType>{DEV}</deviceType><friendlyName>Virtuoso — Renderer Android</friendlyName><manufacturer>Fred BotAIro</manufacturer><modelName>MPF3 Virtuoso</modelName><UDN>{UDN}</UDN><serviceList>{services}</serviceList></device></root>'

_ACTIONS={
 'AVTransport':{'SetNextAVTransportURI':[('InstanceID','in','A_ARG_TYPE_InstanceID'),('NextURI','in','NextAVTransportURI'),('NextURIMetaData','in','NextAVTransportURIMetaData')], 'Next':[('InstanceID','in','A_ARG_TYPE_InstanceID')], 'Previous':[('InstanceID','in','A_ARG_TYPE_InstanceID')], 'SetAVTransportURI':[('InstanceID','in','A_ARG_TYPE_InstanceID'),('CurrentURI','in','AVTransportURI'),('CurrentURIMetaData','in','AVTransportURIMetaData')], 'Play':[('InstanceID','in','A_ARG_TYPE_InstanceID'),('Speed','in','TransportPlaySpeed')], 'Pause':[('InstanceID','in','A_ARG_TYPE_InstanceID')], 'Stop':[('InstanceID','in','A_ARG_TYPE_InstanceID')], 'Seek':[('InstanceID','in','A_ARG_TYPE_InstanceID'),('Unit','in','A_ARG_TYPE_SeekMode'),('Target','in','A_ARG_TYPE_SeekTarget')], 'GetTransportInfo':[('InstanceID','in','A_ARG_TYPE_InstanceID'),('CurrentTransportState','out','TransportState'),('CurrentTransportStatus','out','TransportStatus'),('CurrentSpeed','out','TransportPlaySpeed')], 'GetPositionInfo':[('InstanceID','in','A_ARG_TYPE_InstanceID'),('Track','out','CurrentTrack'),('TrackDuration','out','CurrentTrackDuration'),('TrackMetaData','out','CurrentTrackMetaData'),('TrackURI','out','CurrentTrackURI'),('RelTime','out','RelativeTimePosition'),('AbsTime','out','AbsoluteTimePosition'),('RelCount','out','RelativeCounterPosition'),('AbsCount','out','AbsoluteCounterPosition')], 'GetMediaInfo':[('InstanceID','in','A_ARG_TYPE_InstanceID'),('NrTracks','out','NumberOfTracks'),('MediaDuration','out','CurrentMediaDuration'),('CurrentURI','out','AVTransportURI'),('CurrentURIMetaData','out','AVTransportURIMetaData'),('NextURI','out','NextAVTransportURI'),('NextURIMetaData','out','NextAVTransportURIMetaData'),('PlayMedium','out','PlaybackStorageMedium'),('RecordMedium','out','RecordStorageMedium'),('WriteStatus','out','RecordMediumWriteStatus')], 'GetCurrentTransportActions':[('InstanceID','in','A_ARG_TYPE_InstanceID'),('Actions','out','CurrentTransportActions')]},
 'RenderingControl':{'SetVolume':[('InstanceID','in','A_ARG_TYPE_InstanceID'),('Channel','in','A_ARG_TYPE_Channel'),('DesiredVolume','in','Volume')], 'GetVolume':[('InstanceID','in','A_ARG_TYPE_InstanceID'),('Channel','in','A_ARG_TYPE_Channel'),('CurrentVolume','out','Volume')], 'SetMute':[('InstanceID','in','A_ARG_TYPE_InstanceID'),('Channel','in','A_ARG_TYPE_Channel'),('DesiredMute','in','Mute')], 'GetMute':[('InstanceID','in','A_ARG_TYPE_InstanceID'),('Channel','in','A_ARG_TYPE_Channel'),('CurrentMute','out','Mute')]},
 'ConnectionManager':{'GetProtocolInfo':[('Source','out','SourceProtocolInfo'),('Sink','out','SinkProtocolInfo')], 'GetCurrentConnectionIDs':[('ConnectionIDs','out','CurrentConnectionIDs')], 'GetCurrentConnectionInfo':[('ConnectionID','in','A_ARG_TYPE_ConnectionID'),('RcsID','out','A_ARG_TYPE_RcsID'),('AVTransportID','out','A_ARG_TYPE_AVTransportID'),('ProtocolInfo','out','A_ARG_TYPE_ProtocolInfo'),('PeerConnectionManager','out','A_ARG_TYPE_ConnectionManager'),('PeerConnectionID','out','A_ARG_TYPE_ConnectionID'),('Direction','out','A_ARG_TYPE_Direction'),('Status','out','A_ARG_TYPE_ConnectionStatus')]}}

def _scpd(service):
    acts=_ACTIONS[service]
    names={var for args in acts.values() for _,_,var in args}
    xmlacts=''.join('<action><name>%s</name><argumentList>%s</argumentList></action>'%(a,''.join('<argument><name>%s</name><direction>%s</direction><relatedStateVariable>%s</relatedStateVariable></argument>'%t for t in args)) for a,args in acts.items())
    states=''.join('<stateVariable sendEvents="no"><name>%s</name><dataType>%s</dataType></stateVariable>'%(n,'ui2' if n=='Volume' else 'string') for n in sorted(names))
    return '<?xml version="1.0"?><scpd xmlns="urn:schemas-upnp-org:service-1-0"><specVersion><major>1</major><minor>0</minor></specVersion><actionList>%s</actionList><serviceStateTable>%s</serviceStateTable></scpd>'%(xmlacts,states)

def _track_metadata():
    """Decode the controller-supplied DIDL-Lite without fetching remote URLs."""
    fields={'title':'','artist':'','album':'','albumartist':'','art':''}
    if not _META:
        return fields
    try:
        root=ET.fromstring(_META)
        for node in root.iter():
            name=node.tag.rsplit('}',1)[-1]
            value=(node.text or '').strip()
            if not value:
                continue
            if name=='title' and not fields['title']:
                fields['title']=value
            elif name=='artist':
                role=node.attrib.get('role','').lower()
                if role in ('albumartist','album artist'):
                    fields['albumartist']=value
                elif not fields['artist']:
                    fields['artist']=value
            elif name=='album' and not fields['album']:
                fields['album']=value
            elif name=='albumArtURI' and not fields['art']:
                parsed=urllib.parse.urlsplit(value)
                if parsed.scheme in ('http','https') and parsed.netloc:
                    fields['art']=value
        if not fields['artist']:
            fields['artist']=fields['albumartist']
    except ET.ParseError:
        pass
    return fields


def _play_queue_track():
    """The renderer owns transport and metadata, even if controllers disconnect."""
    global _URI,_META,_NEXT_URI,_NEXT_META,_QUEUE_ACTIVE,_QUEUE_END_HANDLED
    snap=_QUEUE.snapshot()
    index=snap['index']
    if index < 0 or index >= snap['count']:
        raise QueueError('Aucune piste sélectionnée')
    song=snap['tracks'][index]
    _stop_transport()
    _URI= song['uri']
    _META= song.get('metadata','')
    _NEXT_URI=snap['tracks'][index+1]['uri'] if index+1 < snap['count'] else ''
    _NEXT_META=snap['tracks'][index+1].get('metadata','') if _NEXT_URI else ''
    _QUEUE_ACTIVE=True
    _QUEUE_END_HANDLED=False
    _start_transport(_URI,snap['tracks'],index)
    return snap


def _queue_move(direction):
    if _USB_REMOTE and _USB_FULL_QUEUE:
        status=_state()
        snap=_QUEUE.snapshot()
        target=snap['index']+direction
        if not 0<=target<snap['count']:
            raise QueueError('Piste hors de la file')
        if status['state']!='STOPPED':
            result=json.loads(str(_USB_ENGINE().navigateLibraryQueue(direction)))
            if not result.get('ok'):
                raise QueueError(result.get('error') or 'Navigation BitPerfect refusée')
            return _QUEUE.snapshot()
    song,snap=_QUEUE.navigate(direction)
    _play_queue_track()
    return snap


def _queue_auto_advance():
    """Observe completed playback without intervening in ordinary UPnP mode."""
    global _QUEUE_END_HANDLED
    while _RUNNING:
        time.sleep(.75)
        try:
            with LOCK:
                if not _QUEUE_ACTIVE or not _URI or _USB_REMOTE:
                    continue
                st=_state()
                transport=st.get('state','STOPPED')
                # Android reports STOPPED at end; guard startup and user stop.
                position=int(st.get('position_ms') or 0)
                duration=int(st.get('duration_ms') or 0)
                if transport=='PLAYING':
                    _QUEUE_END_HANDLED=False
                elif (transport=='STOPPED' and (st.get('completed') is True or (duration>0 and position>=max(0,duration-1300)))
                      and not _QUEUE_END_HANDLED):
                    _QUEUE_END_HANDLED=True
                    try:_queue_move(1)
                    except QueueError:pass
        except Exception as exc:
            print('[Virtuoso queue monitor]',repr(exc))


def _queue_dispatch(payload, device_id, token):
    """Commands are refused unless the renderer approved a named controller."""
    global _QUEUE_ACTIVE
    if not _PAIRS.authenticate(device_id,token):
        raise PermissionError('Appareil non autorisé')
    command=payload.get('action','')
    if command in ('usb.status','usb.permission','usb.claim','usb.release'):
        # Étape 4A : Controller déjà associé uniquement. Aucune lecture déclenchée.
        from java import jclass
        bridge=jclass('fr.fredbottaro.ultimateaudio.AndroidAudioBridge')
        context=bridge.getContext()
        if context is None:raise QueueError('Contexte Android indisponible')
        session=jclass('fr.fredbottaro.ultimateaudio.UsbExclusiveSession')
        if command=='usb.status':
            devices=json.loads(str(session.devices(context)))
            state=json.loads(str(session.status()))
            devices.update(session=state,permission=json.loads(str(
                jclass('fr.fredbottaro.ultimateaudio.UsbPermissionBridge').status(context))))
            return devices
        device=str(payload.get('device_name') or '')
        if command=='usb.permission':
            if not device:raise QueueError('DAC non sélectionné')
            return json.loads(str(jclass('fr.fredbottaro.ultimateaudio.UsbPermissionBridge').requestByName(context,device)))
        if command=='usb.claim':
            if not device:raise QueueError('DAC non sélectionné')
            # Claim exige une permission Android existante ; aucun octet audio envoyé.
            return json.loads(str(session.claim(context,device)))
        if command=='usb.release':return json.loads(str(session.release()))
    if command in ('usb.library.status','usb.library.stop'):
        from java import jclass
        engine=jclass('fr.fredbottaro.ultimateaudio.UsbExclusiveSession')
        if command=='usb.library.stop':engine.stopLibraryQueue()
        return json.loads(str(engine.libraryQueueStatus()))
    if command=='queue.replace.upnp.usb':
        # Étape 4B : seules les références UPnP sont reçues du Controller.
        # Pas de fallback Android : un échec USB est une erreur visible.
        udn=payload.get('udn','')
        ids=payload.get('ids',[])
        if not isinstance(ids,list) or len(ids)!=2:
            raise QueueError('Étape 4B : deux identifiants UPnP requis')
        resolved=_resolve_upnp_tracks(udn,ids,include_uri=True)
        if not resolved.get('ok'):
            raise QueueError(resolved.get('error','Résolution UPnP impossible'))
        rows=resolved.get('tracks',[])
        if len(rows)!=2 or any(not t.get('found') or not str(t.get('uri','')).startswith(('http://','https://')) for t in rows):
            raise QueueError('Étape 4B : deux ressources audio HTTP(S) DLNA requises')
        from java import jclass
        bridge=jclass('fr.fredbottaro.ultimateaudio.AndroidAudioBridge')
        context=bridge.getContext()
        if context is None:raise QueueError('Contexte Android indisponible')
        engine=jclass('fr.fredbottaro.ultimateaudio.UsbExclusiveSession')
        status=json.loads(str(engine.libraryQueueStatus()))
        if status.get('running'):
            raise QueueError('Une file USB native est déjà en cours')
        # Ne pas remplacer la file UPnP Android : le moteur USB possède sa propre
        # file autonome. Stopper une lecture MediaPlayer éventuelle avant USB.
        _bridge().stop()
        tracks=[{'uri':t['uri'],'title':t.get('title') or t.get('id','Piste')} for t in rows]
        started=json.loads(str(engine.startLibraryQueue(context,json.dumps(tracks,ensure_ascii=False),0)))
        if not started.get('ok') or not started.get('running'):
            raise QueueError('Moteur USB non lancé : '+str(started.get('error') or started.get('message') or started))
        with _USB_DISPLAY_LOCK:
            _USB_DISPLAY_TRACKS[:]=[{'title':t.get('title') or 'Piste',
                'artist':t.get('artist',''),'album':t.get('album',''),
                'art':t.get('art',''),'duration':_duration_seconds(t.get('duration'))} for t in rows]
        return {'ok':True,'usb':started,'resolved':[{'id':t.get('id'),'title':t.get('title',''),
            'duration':t.get('duration','')} for t in rows],
            'message':'File USB native démarrée (résultat sonore et fréquence à vérifier sur le DAC)'}
    if command=='queue.replace.upnp':
        # Étape 3 : le Renderer résout indépendamment les IDs ; aucun URL ni
        # métadonnée musicale ne vient du Controller. Résoudre AVANT de remplacer
        # la file afin que tout échec laisse la session précédente intacte.
        udn=payload.get('udn','')
        ids=payload.get('ids',[])
        if not isinstance(ids,list) or len(ids)!=2:
            raise QueueError('Étape 3 : exactement deux pistes UPnP requises')
        resolved=_resolve_upnp_tracks(udn,ids,include_uri=True)
        if not resolved.get('ok'):
            raise QueueError(resolved.get('error','Résolution UPnP impossible'))
        rows=resolved.get('tracks',[])
        if len(rows)!=2 or any(not t.get('found') or not t.get('uri') for t in rows):
            raise QueueError('Piste UPnP non résolue : '+', '.join(t.get('error') or t.get('id','?') for t in rows if not t.get('found')))
        tracks=[{'uri':t['uri'],'title':t.get('title',''),'artist':t.get('artist',''),
                 'album':t.get('album',''),'art':t.get('art',''),'metadata':'','duration':str(_duration_seconds(t.get('duration')))} for t in rows]
        with LOCK:
            snap=_QUEUE.replace(tracks,0,payload.get('expected_revision'),controller=device_id)
            _play_queue_track()
            return {'ok':True,'queue':snap,'resolved':[{'id':t['id'],'title':t.get('title',''),
                    'duration':t.get('duration',''),'art':bool(t.get('art'))} for t in rows]}
    with LOCK:
        if command=='queue.replace':
            tracks=payload.get('tracks')
            index=payload.get('index',0)
            # Validate BEFORE changing playback.
            checked=_QUEUE._validate(tracks)
            snap=_QUEUE.replace(checked,index,payload.get('expected_revision'),controller=device_id)
            if checked:_play_queue_track()
            elif _USB_REMOTE:
                _stop_transport(); _QUEUE_ACTIVE=False
            return snap
        if command=='queue.state':
            status=_state()
            snap=_QUEUE.snapshot()
            snap.update(transport=status.get('state','STOPPED'),position_ms=status.get('position_ms',0),duration_ms=status.get('duration_ms',0),current_uri=_URI)
            if _USB_REMOTE:
                snap.update(audio_engine='virtuoso',usb_error=status.get('error',''),native_rate_hz=status.get('native_rate_hz'),native_bits=status.get('native_bits'))
            return snap
        if command=='queue.next':return _queue_move(1)
        if command=='queue.previous':return _queue_move(-1)
        if command=='transport.pause':
            if _state().get('state')=='PLAYING':_pause_transport()
            return _QUEUE.snapshot()
        if command=='transport.play':
            state=_state().get('state')
            if state=='PAUSED_PLAYBACK':_pause_transport()
            elif _QUEUE_ACTIVE and (not _USB_REMOTE or state=='STOPPED'):_play_queue_track()
            return _QUEUE.snapshot()
    raise QueueError('Commande inconnue')


def now_playing():
    """Playback snapshot for Virtuoso's existing WebView UI."""
    usb=None if _USB_REMOTE else _usb_display_status()
    if usb:return usb
    with LOCK:
        if not _URI:
            return None
        state=_state()
        playback=state.get('state','STOPPED')
        if playback not in ('PLAYING','PAUSED_PLAYBACK') and not (_USB_REMOTE and (playback=='TRANSITIONING' or state.get('error'))):
            return None
        fields=_track_metadata()
        if _QUEUE_ACTIVE:
            q=_QUEUE.snapshot()
            if 0<=q['index']<q['count']:
                tr=q['tracks'][q['index']]
                for key in ('title','artist','album','art'):
                    if tr.get(key):fields[key]=tr[key]
        if not fields['title']:
            fields['title']=urllib.parse.unquote(urllib.parse.urlsplit(_URI).path.rsplit('/',1)[-1]) or 'Piste réseau'
        # Source metadata is authoritative while MediaPlayer has not supplied its duration.
        queue_track = (_QUEUE.snapshot()['tracks'][_QUEUE.snapshot()['index']] if _QUEUE_ACTIVE and 0 <= _QUEUE.snapshot()['index'] < _QUEUE.snapshot()['count'] else {})
        display = _queue_display_track(queue_track) if queue_track else {}
        for key in ('title','artist','album','art'):
            if display.get(key):fields[key]=display[key]
        fields['uri']=_URI
        reported=float(state.get('duration_ms',0) or 0)/1000
        effective_duration=reported if reported>0 else float(display.get('duration') or 0)
        return dict(fields,active=playback!='STOPPED',external_renderer=True,transport=playback,
                    pos=float(state.get('position_ms',0) or 0)/1000,
                    duration=effective_duration,
                    renderer_name='Virtuoso — Renderer BitPerfect' if _USB_REMOTE else 'Virtuoso — Renderer Android',
                    album_id='__virtuoso_external_renderer__',mode='normal',
                    next_ready=bool(_NEXT_URI),index=(_QUEUE.snapshot()['index'] if _QUEUE_ACTIVE else 0),
                     count=(_QUEUE.snapshot()['count'] if _QUEUE_ACTIVE else 1),
                     **({'audio_engine':'virtuoso','audio_output':'android','usb_native':True,
                         'native_rate_hz':state.get('native_rate_hz'),'native_bits':state.get('native_bits'),
                         'usb_error':state.get('error',''),'usb_message':state.get('usb_message','')} if _USB_REMOTE else {}))



def _queue_display_track(tr):
    """Extract DIDL-Lite metadata for all tracks, without network requests."""
    row={key: tr.get(key, '') for key in ('title', 'artist', 'album', 'art', 'uri')}
    row.update(duration=0, disc=1, track=0)
    # Some controller queue protocols provide duration outside the DIDL element.
    for key in ('duration', 'duration_seconds'):
        try:
            seconds=float(tr.get(key) or 0)
            if seconds>0:row['duration']=seconds;break
        except (ValueError,TypeError):pass
    raw=tr.get('metadata') or ''
    if raw:
        try:
            root=ET.fromstring(raw)
            for elem in root.iter():
                name=elem.tag.rsplit('}',1)[-1]
                val=(elem.text or '').strip()
                if name in ('title','artist','album') and val and not row[name]:row[name]=val
                elif name=='albumArtURI' and val and not row['art']:
                    parsed=urllib.parse.urlsplit(val)
                    if parsed.scheme in ('http','https') and parsed.netloc:row['art']=val
                elif name in ('originalTrackNumber','trackNumber') and val:
                    try:row['track']=int(val)
                    except ValueError:pass
                elif name in ('discNumber','disc') and val:
                    try:row['disc']=max(1,int(val))
                    except ValueError:pass
                elif name=='res':
                    duration=elem.attrib.get('duration','')
                    try:
                        parts=duration.split(':')
                        if len(parts)==3:row['duration']=float(parts[0])*3600+float(parts[1])*60+float(parts[2])
                        elif len(parts)==2:row['duration']=float(parts[0])*60+float(parts[1])
                    except ValueError:pass
        except ET.ParseError:pass
    return row


def local_queue_jump(index):
    usb=None if _USB_REMOTE else _usb_display_status()
    if usb:
        with _USB_DISPLAY_LOCK:
            if not isinstance(index,int) or not 0<=index<len(_USB_DISPLAY_TRACKS):
                raise RuntimeError('Piste hors de la file USB')
        from java import jclass
        current=int(usb.get('index',0))
        if index==current:return {'ok':True,'index':index}
        engine=jclass('fr.fredbottaro.ultimateaudio.UsbExclusiveSession')
        if abs(index-current)!=1:raise RuntimeError('Navigation USB disponible piste par piste')
        result=json.loads(str(engine.navigateLibraryQueue(index-current)))
        if not result.get('ok'):raise RuntimeError(result.get('error','Navigation USB impossible'))
        return result
    """Select a remote-queue track from the on-device UI only."""
    global _QUEUE_END_HANDLED
    with LOCK:
        if _USB_REMOTE:_state()
        if not _QUEUE_ACTIVE:raise RuntimeError('Aucune file distante complète')
        snap=_QUEUE.snapshot()
        if not isinstance(index,int) or not 0<=index<snap['count']:
            raise RuntimeError('Piste hors de la file')
        if _USB_REMOTE and _USB_FULL_QUEUE:
            _state(); current=_QUEUE.snapshot()['index']
            if index==current:return {'ok':True,'index':index}
            if _state()['state']!='STOPPED':
                result=json.loads(str(_USB_ENGINE().navigateLibraryQueue(index-current)))
                if not result.get('ok'):raise RuntimeError(result.get('error') or 'Navigation BitPerfect refusée')
                return result
        with _QUEUE.lock:
            _QUEUE.index=index
            _QUEUE.revision+=1
        _play_queue_track()
        return {'ok':True,'index':index}


def local_queue_snapshot():
    usb=None if _USB_REMOTE else _usb_display_status()
    if usb:
        with _USB_DISPLAY_LOCK:tracks=[dict(t) for t in _USB_DISPLAY_TRACKS]
        return {'active':True,'tracks':tracks,'index':usb['index'],
                'count':len(tracks),'complete':True,'usb_native':True}
    """On-device WebView: current renderer queue, not the local catalogue.

    Never expose pairing tokens or confuse the external queue with STATE items.
    """
    with LOCK:
        if not _URI:
            return {'active': False, 'tracks': [], 'index': -1, 'count': 0}
        if _QUEUE_ACTIVE:
            if _USB_REMOTE:_state()
            snap = _QUEUE.snapshot()
            return {'active': True, 'tracks': [
                _queue_display_track(tr)
                for tr in snap.get('tracks', [])],
                'index': snap.get('index', -1), 'count': snap.get('count', 0),
                'complete': True}
        meta = _track_metadata()
        current = {key: meta.get(key, '') for key in ('title', 'artist', 'album', 'art')}
        return {'active': True, 'tracks': [current], 'index': 0,
                'count': 1, 'complete': False}


def local_control(operation, value=None):
    usb=None if _USB_REMOTE else _usb_display_status()
    if usb:
        from java import jclass
        engine=jclass('fr.fredbottaro.ultimateaudio.UsbExclusiveSession')
        if operation=='stop':engine.stopLibraryQueue();return {'ok':True}
        if operation=='playpause':return json.loads(str(engine.pauseResumeLibraryQueue()))
        if operation=='nav':
            result=json.loads(str(engine.navigateLibraryQueue(int(value))))
            if not result.get('ok'):raise RuntimeError(result.get('error','Navigation USB refusée'))
            return result
        raise RuntimeError('Déplacement temporel USB non disponible')
    """Route on-device player controls to the active remote-renderer playback."""
    with LOCK:
        if not _URI:
            raise RuntimeError('Aucune lecture renderer active')
        bridge=_bridge()
        state=_state()
        transport=state.get('state','STOPPED')
        if operation=='playpause':
            if transport in ('PLAYING','PAUSED_PLAYBACK'):
                _pause_transport()
            elif transport!='TRANSITIONING':
                _start_transport(_URI)
        elif operation=='stop':
            global _QUEUE_ACTIVE
            _QUEUE_ACTIVE=False
            _stop_transport()
        elif operation=='seek':
            if value is None:
                raise RuntimeError('Position de lecture absente')
            _seek_transport(max(0,int(float(value)*1000)))
        elif operation=='nav':
            if _QUEUE_ACTIVE:
                _queue_move(1 if int(value or 0)>0 else -1)
            elif int(value or 0)>0 and _NEXT_URI:
                _advance_next()
            elif int(value or 0)>0:
                raise RuntimeError('Virtuoso est piloté par un appareil extérieur qui ne lui a pas communiqué la piste suivante.')
            else:
                raise RuntimeError('Virtuoso est piloté par un appareil extérieur qui ne lui a pas communiqué la piste précédente.')
        else:
            raise RuntimeError('Commande renderer inconnue : '+str(operation))
        return {'ok':True,'renderer':True,'state':_state().get('state','STOPPED')}


def _advance_next():
    """Advance only when the external controller explicitly supplied a next track."""
    global _URI,_META,_NEXT_URI,_NEXT_META
    if not _NEXT_URI:
        raise RuntimeError('Piste suivante non communiquée par le contrôleur externe')
    _stop_transport()
    _URI, _META = _NEXT_URI, _NEXT_META
    _NEXT_URI, _NEXT_META = '', ''
    _start_transport(_URI)

def _action(svc,action,p):
    global _URI,_META,_NEXT_URI,_NEXT_META,_MUTED_PREVIOUS,_QUEUE_ACTIVE
    bridge=_bridge()
    if p.get('InstanceID','0')!='0':raise ValueError('InstanceID incorrect')
    if svc=='AVTransport':
        if action=='SetAVTransportURI':
            uri=p.get('CurrentURI','').strip(); parsed=urllib.parse.urlparse(uri)
            if parsed.scheme not in ('http','https'):raise ValueError('Seuls HTTP(S) sont autorisés')
            with LOCK:
                _stop_transport();_QUEUE_ACTIVE=False;_URI=uri;_META=p.get('CurrentURIMetaData','');_NEXT_URI='';_NEXT_META=''
            return {}
        if action=='SetNextAVTransportURI':
            uri=p.get('NextURI','').strip()
            if uri and urllib.parse.urlparse(uri).scheme not in ('http','https'):
                raise ValueError('Seuls HTTP(S) sont autorisés')
            with LOCK:
                _NEXT_URI=uri
                _NEXT_META=p.get('NextURIMetaData','') if uri else ''
            return {}
        if action=='Previous':
            with LOCK:
                if not _QUEUE_ACTIVE:raise ValueError('Aucune file Virtuoso active')
                _queue_move(-1)
            return {}
        if action=='Next':
            with LOCK:
                if _QUEUE_ACTIVE:_queue_move(1)
                else:_advance_next()
            return {}
        if action=='Play':
            with LOCK:
                if not _URI:raise ValueError('Aucune URI')
                state=_state().get('state','STOPPED')
                if state=='PAUSED_PLAYBACK':_pause_transport()
                elif state not in ('PLAYING','TRANSITIONING'):
                    if _QUEUE_ACTIVE:_play_queue_track()
                    else:_start_transport(_URI)
            return {}
        if action=='Pause':
            if _state().get('state')=='PLAYING':_pause_transport()
            return {}
        if action=='Stop':
            with LOCK:
                _QUEUE_ACTIVE=False
                _stop_transport()
            return {}
        if action=='Seek':
            if p.get('Unit')!='REL_TIME':raise ValueError('Unité Seek non prise en charge')
            _seek_transport(int(_seconds(p.get('Target','00:00:00'))*1000));return {}
        state=_state();transport=state.get('state','STOPPED')
        if transport not in ('PLAYING','PAUSED_PLAYBACK','TRANSITIONING'):transport='STOPPED'
        pos=_hms(state.get('position_ms',0));dur=_hms(state.get('duration_ms',0))
        if action=='GetTransportInfo':return {'CurrentTransportState':transport,'CurrentTransportStatus':'ERROR_OCCURRED' if state.get('error') else 'OK','CurrentSpeed':'1'}
        if action=='GetPositionInfo':return {'Track':'1' if _URI else '0','TrackDuration':dur,'TrackMetaData':_META,'TrackURI':_URI,'RelTime':pos,'AbsTime':pos,'RelCount':'0','AbsCount':'0'}
        if action=='GetMediaInfo':return {'NrTracks':'1' if _URI else '0','MediaDuration':dur,'CurrentURI':_URI,'CurrentURIMetaData':_META,'NextURI':_NEXT_URI,'NextURIMetaData':_NEXT_META,'PlayMedium':'NETWORK','RecordMedium':'NOT_IMPLEMENTED','WriteStatus':'NOT_IMPLEMENTED'}
        if action=='GetCurrentTransportActions':return {'Actions':('Play,Stop,Pause'+('' if _USB_REMOTE or _USB_SELECTED() else ',Seek')+(',Next' if _NEXT_URI else '')+(',Previous' if _QUEUE_ACTIVE and _QUEUE.snapshot()['index']>0 else '')) if _URI else 'Play'}
    elif svc=='RenderingControl':
        if p.get('Channel','Master')!='Master':raise ValueError('Channel inconnu')
        if _USB_REMOTE or _USB_SELECTED():
            if action=='GetVolume':return {'CurrentVolume':'100'}
            if action=='GetMute':return {'CurrentMute':'0'}
            if action in ('SetVolume','SetMute'):raise ValueError('Volume BitPerfect fixe : utilise le DAC')
        if action=='SetVolume':bridge.setVolumePercent(max(0,min(100,int(p.get('DesiredVolume','0')))));return {}
        if action=='GetVolume':return {'CurrentVolume':str(bridge.getVolumePercent())}
        if action=='SetMute':
            if p.get('DesiredMute','0')=='1':
                _MUTED_PREVIOUS=int(bridge.getVolumePercent()) or _MUTED_PREVIOUS
                bridge.setVolumePercent(0)
            elif int(bridge.getVolumePercent())==0:bridge.setVolumePercent(_MUTED_PREVIOUS)
            return {}
        if action=='GetMute':return {'CurrentMute':'1' if bridge.getVolumePercent()==0 else '0'}
    elif svc=='ConnectionManager':
        if action=='GetProtocolInfo':return {'Source':'','Sink':'http-get:*:audio/mpeg:*,http-get:*:audio/flac:*,http-get:*:audio/x-flac:*,http-get:*:audio/mp4:*,http-get:*:audio/wav:*'}
        if action=='GetCurrentConnectionIDs':return {'ConnectionIDs':'0'}
        if action=='GetCurrentConnectionInfo':return {'RcsID':'0','AVTransportID':'0','ProtocolInfo':'','PeerConnectionManager':'','PeerConnectionID':'-1','Direction':'Input','Status':'OK'}
    raise ValueError('Action non prise en charge')

# Etape 1 : contrôle du MediaServer connu du Renderer, sans lecture ni scan musical.
def _check_media_server(udn):
    import urllib.request
    if not isinstance(udn,str) or not udn.lower().startswith('uuid:') or len(udn)>140:
        return {'ok':False,'reachable':False,'error':'UUID UPnP invalide'}
    found={}; sock=socket.socket(socket.AF_INET,socket.SOCK_DGRAM,socket.IPPROTO_UDP)
    try:
        sock.settimeout(.35)
        request=('M-SEARCH * HTTP/1.1\r\nHOST: 239.255.255.250:1900\r\nMAN: "ssdp:discover"\r\nMX: 1\r\nST: urn:schemas-upnp-org:device:MediaServer:1\r\n\r\n').encode('ascii')
        sock.sendto(request,('239.255.255.250',1900))
        end=time.monotonic()+2.0
        while time.monotonic()<end:
            try: data,_=sock.recvfrom(8192)
            except socket.timeout: continue
            headers={}
            for line in data.decode('utf-8','replace').splitlines()[1:]:
                if ':' in line:
                    k,v=line.split(':',1);headers[k.lower().strip()]=v.strip()
            loc=headers.get('location',''); usn=headers.get('usn','').split('::')[0]
            if not loc or usn.casefold()!=udn.casefold():continue
            parsed=urllib.parse.urlparse(loc)
            if parsed.scheme!='http' or not parsed.hostname:continue
            try:
                with urllib.request.urlopen(loc,timeout=2) as response:
                    root=ET.fromstring(response.read(262144))
                identity=next(((e.text or '').strip() for e in root.iter() if e.tag.rsplit('}',1)[-1]=='UDN'),'')
                if identity.casefold()!=udn.casefold():continue
                name=next(((e.text or '').strip() for e in root.iter() if e.tag.rsplit('}',1)[-1]=='friendlyName'),'')
                has_content=any((e.text or '').find('ContentDirectory')>=0 for e in root.iter() if e.tag.rsplit('}',1)[-1]=='serviceType')
                return {'ok':True,'reachable':bool(has_content),'udn':identity,'name':name,'error':'' if has_content else 'ContentDirectory absent'}
            except (OSError,ET.ParseError,ValueError):continue
    finally:sock.close()
    return {'ok':True,'reachable':False,'udn':udn,'error':'MediaServer non découvert ou non accessible depuis Android'}

# Étape 2 : résolution en lecture seule d'identifiants UPnP sur le serveur trouvé
# à l'étape 1. Aucune modification de file ni de moteur audio.
def _resolve_upnp_tracks(udn, ids, include_uri=False):
    import urllib.request
    if not isinstance(udn,str) or not udn.lower().startswith('uuid:') or len(udn)>140:
        return {'ok':False,'error':'Identifiant de serveur invalide'}
    if not isinstance(ids,list) or not 1<=len(ids)<=2 or any(not isinstance(i,str) or not i or len(i)>256 for i in ids):
        return {'ok':False,'error':'Deux identifiants de pistes au maximum sont attendus'}
    # Une recherche SSDP indépendante est essentielle : jamais d'URL fournie par le Remote.
    sock=socket.socket(socket.AF_INET,socket.SOCK_DGRAM,socket.IPPROTO_UDP)
    location=None
    try:
        sock.settimeout(.35)
        sock.sendto(('M-SEARCH * HTTP/1.1\r\nHOST: 239.255.255.250:1900\r\nMAN: "ssdp:discover"\r\nMX: 1\r\nST: urn:schemas-upnp-org:device:MediaServer:1\r\n\r\n').encode(),('239.255.255.250',1900))
        end=time.monotonic()+3
        while time.monotonic()<end:
            try: raw,_=sock.recvfrom(8192)
            except socket.timeout:continue
            headers={}
            for line in raw.decode('utf-8','replace').splitlines()[1:]:
                if ':' in line:
                    k,v=line.split(':',1);headers[k.lower().strip()]=v.strip()
            if headers.get('usn','').split('::')[0].casefold()==udn.casefold():
                loc=headers.get('location','')
                if urllib.parse.urlparse(loc).scheme=='http':location=loc;break
    finally:sock.close()
    if not location:return {'ok':False,'error':'Serveur non découvert sur Android'}
    try:
        from urllib.parse import urljoin
        with urllib.request.urlopen(location,timeout=4) as resp:root=ET.fromstring(resp.read(262144))
        identity=next(((e.text or '').strip() for e in root.iter() if e.tag.rsplit('}',1)[-1]=='UDN'),'')
        if identity.casefold()!=udn.casefold():return {'ok':False,'error':'UUID serveur non concordant'}
        control=None;service_type=None
        for svc in root.iter():
            if svc.tag.rsplit('}',1)[-1]!='service':continue
            fields={e.tag.rsplit('}',1)[-1]:(e.text or '').strip() for e in svc}
            if 'ContentDirectory' in fields.get('serviceType',''):
                service_type=fields['serviceType'];control=urljoin(location,fields.get('controlURL',''));break
        if not control:return {'ok':False,'error':'ContentDirectory absent'}
        tracks=[]
        for object_id in ids:
            payload=('<?xml version="1.0"?><s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/"><s:Body>'
              '<u:Browse xmlns:u="'+html.escape(service_type,quote=True)+'"><ObjectID>'+html.escape(object_id)+'</ObjectID>'
              '<BrowseFlag>BrowseMetadata</BrowseFlag><Filter>*</Filter><StartingIndex>0</StartingIndex>'
              '<RequestedCount>1</RequestedCount><SortCriteria></SortCriteria></u:Browse></s:Body></s:Envelope>').encode()
            req=urllib.request.Request(control,data=payload,headers={'Content-Type':'text/xml; charset="utf-8"','SOAPACTION':'"'+service_type+'#Browse"'},method='POST')
            with urllib.request.urlopen(req,timeout=8) as response: envelope=ET.fromstring(response.read(524288))
            result=next(((e.text or '') for e in envelope.iter() if e.tag.rsplit('}',1)[-1]=='Result'),None)
            if result is None:raise ValueError('Réponse Browse sans Result')
            didl=ET.fromstring(result)
            item=next((e for e in didl if e.tag.rsplit('}',1)[-1]=='item' and e.attrib.get('id')==object_id),None)
            if item is None:
                tracks.append({'id':object_id,'found':False,'error':'Piste introuvable'});continue
            fields={}
            for e in item:
                key=e.tag.rsplit('}',1)[-1].lower()
                if key in ('title','artist','album','albumarturi') and key not in fields:fields[key]=(e.text or '').strip()
            res=next((e for e in item if e.tag.rsplit('}',1)[-1]=='res' and (e.text or '').strip()),None)
            record={'id':object_id,'found':res is not None,'title':fields.get('title',''),'artist':fields.get('artist',''),
                'album':fields.get('album',''),'art':urljoin(location,fields.get('albumarturi','')) if fields.get('albumarturi') else '',
                'duration':res.attrib.get('duration','') if res is not None else '',
                'audio_available':res is not None}
            if include_uri:
                uri=urljoin(location,(res.text or '').strip()) if res is not None else ''
                parsed_uri=urllib.parse.urlsplit(uri)
                if parsed_uri.scheme not in ('http','https') or not parsed_uri.hostname or parsed_uri.hostname in ('127.0.0.1','localhost','::1'):
                    record['found']=False
                    record['error']='URL audio inaccessible depuis le réseau'
                else: record['uri']=uri
            tracks.append(record)
        return {'ok':True,'udn':identity,'tracks':tracks,'playback_started':False}
    except Exception as exc:return {'ok':False,'error':'Résolution DLNA impossible : '+str(exc)[:300]}

class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self,*args):pass
    def _send(self,body,code=200,type='text/xml; charset="utf-8"'):
        b=body.encode('utf-8');self.send_response(code);self.send_header('Content-Type',type);self.send_header('Content-Length',str(len(b)));self.end_headers();self.wfile.write(b)
    def do_GET(self):
        path=urllib.parse.urlparse(self.path).path
        if path=='/virtuoso/discovery/v1/check-server':
            params=urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            return self._send(json.dumps(_check_media_server((params.get('udn') or [''])[0])),type='application/json')
        if path=='/virtuoso/discovery/v1/resolve-tracks':
            params=urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            return self._send(json.dumps(_resolve_upnp_tracks((params.get('udn') or [''])[0],params.get('id') or [])),type='application/json')
        if path=='/virtuoso/queue/v1/capabilities':
            return self._send(json.dumps({'protocol':1,'queue':True,'pairing':'renderer-approval-required','enabled':True}),type='application/json')
        if path=='/device.xml':return self._send(_device())
        if path in ('/AVTransport.xml','/RenderingControl.xml','/ConnectionManager.xml'):return self._send(_scpd(path[1:-4]))
        self.send_error(404)
    def do_POST(self):
        try:
            if urllib.parse.urlparse(self.path).path=='/virtuoso/queue/v1/pair':
                length=int(self.headers.get('Content-Length','0'))
                if not 0<length<=2048:return self._send(json.dumps({'error':'Requête invalide'}),400,'application/json')
                try:
                    req=json.loads(self.rfile.read(length))
                    did=req['device_id']; name=str(req['name'])[:100]
                    if not isinstance(did,str) or not 1<=len(did)<=128 or not name:raise ValueError('Identité invalide')
                    # Blocking wait happens on HTTP worker, not playback or UI thread.
                    if not _bridge().approveController(name):
                        return self._send(json.dumps({'error':'Association refusée ou expirée'}),403,'application/json')
                    rid=_PAIRS.request(did,name)
                    token=_PAIRS.approve(rid)
                    _pairs_save()
                    return self._send(json.dumps({'device_id':did,'token':token,'protocol':1}),type='application/json')
                except (ValueError,KeyError,TypeError) as e:
                    return self._send(json.dumps({'error':str(e)}),400,'application/json')
            if urllib.parse.urlparse(self.path).path=='/virtuoso/queue/v1/command':
                length=int(self.headers.get('Content-Length','0'))
                if not 0<length<=2097152:return self._send(json.dumps({'error':'Payload trop volumineux'}),413,'application/json')
                try:
                    payload=json.loads(self.rfile.read(length))
                    if not isinstance(payload,dict):raise QueueError('Objet JSON requis')
                    answer=_queue_dispatch(payload,self.headers.get('X-Virtuoso-Device',''),self.headers.get('X-Virtuoso-Token',''))
                    return self._send(json.dumps(answer),type='application/json')
                except PermissionError as e:return self._send(json.dumps({'error':str(e)}),403,'application/json')
                except (QueueError,ValueError,RuntimeError) as e:return self._send(json.dumps({'error':str(e)}),409,'application/json')
            svc=self.path.strip('/').split('/')[0]
            if svc not in _ACTIONS:raise ValueError('Service inconnu')
            length=int(self.headers.get('Content-Length','0'))
            if length>65536:raise ValueError('SOAP trop volumineux')
            root=ET.fromstring(self.rfile.read(length))
            body=next((x for x in root.iter() if x.tag.rsplit('}',1)[-1]=='Body'),None)
            if body is None or not len(body):raise ValueError('SOAP Body absent')
            cmd=body[0];action=cmd.tag.rsplit('}',1)[-1]
            p={x.tag.rsplit('}',1)[-1]:(x.text or '') for x in cmd}
            result=_action(svc,action,p)
            typ={'AVTransport':AV,'RenderingControl':RC,'ConnectionManager':CM}[svc]
            content=''.join('<%s>%s</%s>'%(k,_xml(v),k) for k,v in result.items())
            self._send('<s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/"><s:Body><u:%sResponse xmlns:u="%s">%s</u:%sResponse></s:Body></s:Envelope>'%(action,typ,content,action))
        except Exception as e:
            # UPnP SOAP fault (invalid action/args). The HTTP status is significant.
            self._send('<s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/"><s:Body><s:Fault><faultcode>s:Client</faultcode><faultstring>%s</faultstring></s:Fault></s:Body></s:Envelope>'%_xml(e),500)

def _notify(st,alive=True):
    if _ip()=='127.0.0.1':return
    msg=('NOTIFY * HTTP/1.1\r\nHOST: 239.255.255.250:1900\r\nCACHE-CONTROL: max-age=1800\r\nLOCATION: %s/device.xml\r\nNT: %s\r\nNTS: ssdp:%s\r\nSERVER: Android/1.0 UPnP/1.0 Virtuoso/0.77\r\nUSN: %s::%s\r\n\r\n'%(_base(),st,'alive' if alive else 'byebye',UDN,st)).encode()
    sock=socket.socket(socket.AF_INET,socket.SOCK_DGRAM)
    try:sock.sendto(msg,('239.255.255.250',1900))
    finally:sock.close()

def _ssdp():
    sock=socket.socket(socket.AF_INET,socket.SOCK_DGRAM,socket.IPPROTO_UDP)
    try:
        sock.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)
        sock.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEPORT,1) if hasattr(socket,'SO_REUSEPORT') else None
        sock.bind(('',1900))
        sock.setsockopt(socket.IPPROTO_IP,socket.IP_ADD_MEMBERSHIP,struct.pack('4s4s',socket.inet_aton('239.255.255.250'),socket.inet_aton('0.0.0.0')))
        sock.settimeout(2);last=0
        while _RUNNING:
            if time.monotonic()-last>600:
                for st in (UDN,DEV,AV,RC,CM):_notify(st)
                last=time.monotonic()
            try:data,remote=sock.recvfrom(8192)
            except socket.timeout:continue
            msg=data.decode('utf-8','replace').lower()
            if not msg.startswith('m-search ') or 'ssdp:discover' not in msg:continue
            for st in (UDN,DEV,AV,RC,CM):
                if 'st: ssdp:all' not in msg and 'st: '+st.lower() not in msg:continue
                response=('HTTP/1.1 200 OK\r\nCACHE-CONTROL: max-age=1800\r\nEXT:\r\nLOCATION: %s/device.xml\r\nSERVER: Android/1.0 UPnP/1.0 Virtuoso/0.77\r\nST: %s\r\nUSN: %s::%s\r\n\r\n'%(_base(),st,UDN,st)).encode()
                sock.sendto(response,remote)
    except OSError as e:print('[Virtuoso Renderer] SSDP indisponible:',repr(e))
    finally:sock.close()

def start(bridge):
    global _RUNNING,_HTTP,_BRIDGE
    with LOCK:
        if _RUNNING:return True
        _BRIDGE=bridge
        _pairs_load()
        try:_HTTP=http.server.ThreadingHTTPServer(('0.0.0.0',PORT),Handler)
        except OSError as e:print('[Virtuoso Renderer] HTTP indisponible:',repr(e));return False
        _RUNNING=True
        threading.Thread(target=_HTTP.serve_forever,name='virtuoso-renderer-http',daemon=True).start()
        threading.Thread(target=_ssdp,name='virtuoso-renderer-ssdp',daemon=True).start()
        threading.Thread(target=_queue_auto_advance,name='virtuoso-queue-autonext',daemon=True).start()
        return True

def stop():
    global _RUNNING,_HTTP
    with LOCK:
        if not _RUNNING:return
        _RUNNING=False
        http=_HTTP;_HTTP=None
    if http:http.shutdown();http.server_close()
