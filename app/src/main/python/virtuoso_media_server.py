"""Virtuoso 0.71: opt-in LAN DLNA MediaServer for *local SAF catalogues only*.
No SMB/third-party UPnP re-publication. No transcoding. Android process lifetime.
"""
import re
import hashlib
import html
import http.server
import ipaddress
import json
import mimetypes
import os
from pathlib import Path
import socket
import struct
import threading
import time
import urllib.parse
import xml.etree.ElementTree as ET

PORT = 9199
from virtuoso_device_identity import device_uuid
UUID = device_uuid('server')
UDN = 'uuid:' + UUID
DEVICE = 'urn:schemas-upnp-org:device:MediaServer:1'
CD = 'urn:schemas-upnp-org:service:ContentDirectory:1'
CM = 'urn:schemas-upnp-org:service:ConnectionManager:1'
_LOCK = threading.RLock()
_RUNNING = False
_HTTP = None
_PROVIDER = None
_CACHE_LOCK = threading.RLock()
_TREE_CACHE = (None, None, None)
_UPDATE_ID = 1
_UPDATE_STAMP = None


def _local_ip():
    s=socket.socket(socket.AF_INET,socket.SOCK_DGRAM)
    try:
        s.connect(('192.0.2.1',80))
        return s.getsockname()[0]
    except OSError: return '127.0.0.1'
    finally: s.close()


def _url(): return 'http://%s:%s' % (_local_ip(),PORT)


def _catalogue_path(provider, uri):
    """Prefer the live SAF catalogue written by LocalLibraryBridge.

    Fall back to FredPlayer's persisted source cache. If both exist, use the
    newest one so a progressive SAF publication becomes visible immediately.
    """
    candidates=[]
    try:
        bridge=provider._android_local_bridge()
        if bridge is not None:
            live=Path(str(bridge.getCatalogPath(uri) or ''))
            if live.is_file(): candidates.append(live)
    except Exception:
        pass
    try:
        key=provider._safe_source_key('local:'+uri)
        cached=Path.home()/'.fredplayer'/'cache'/'sources'/key/'local_catalog.json'
        if cached.is_file(): candidates.append(cached)
    except Exception:
        pass
    if not candidates:return None
    def stamp(path):
        try:return path.stat().st_mtime_ns
        except OSError:return 0
    return max(candidates,key=stamp)


def _catalogue_stamp():
    p=_PROVIDER
    if p is None:return ()
    try:libraries=p.load_local_prefs().get('libraries',[])
    except Exception:return ()
    stamp=[]
    for lib in libraries:
        if not isinstance(lib,dict) or not lib.get('share',False):continue
        uri=str(lib.get('uri') or '')
        if not uri:continue
        path=_catalogue_path(p,uri)
        try:
            st=path.stat() if path else None
            stamp.append((uri,str(lib.get('name') or ''),bool(lib.get('share')),str(path or ''),st.st_mtime_ns if st else 0,st.st_size if st else 0))
        except OSError:
            stamp.append((uri,str(lib.get('name') or ''),bool(lib.get('share')),str(path or ''),0,0))
    return tuple(stamp)


def _system_update_id():
    global _UPDATE_ID,_UPDATE_STAMP,_TREE_CACHE
    stamp=_catalogue_stamp()
    with _CACHE_LOCK:
        if _UPDATE_STAMP is None:
            _UPDATE_STAMP=stamp
        elif stamp!=_UPDATE_STAMP:
            _UPDATE_STAMP=stamp
            _UPDATE_ID=(_UPDATE_ID+1)%4294967296
            _TREE_CACHE=(None,None,None)
        return _UPDATE_ID


def _catalogue_diagnostics():
    """Read-only diagnostics for opt-in local SAF shares; never expose SAF URIs to LAN."""
    p=_PROVIDER
    if p is None:return {'provider':False,'libraries':[]}
    try:
        prefs=p.load_local_prefs();libraries=prefs.get('libraries',[])
    except Exception as exc:
        return {'provider':True,'error':type(exc).__name__,'libraries':[]}
    found=[]
    for lib in libraries:
        if not isinstance(lib,dict):continue
        uri=str(lib.get('uri') or '')
        if not uri:continue
        share=bool(lib.get('share',False))
        entry={'name':str(lib.get('name') or 'Bibliothèque locale'),'share':share,
               'show':bool(lib.get('show',True)),'catalogue_present':False,
               'tracks':0,'usable_tracks':0}
        if share:
            path=_catalogue_path(p,uri)
            entry['catalogue_present']=bool(path and path.is_file())
            entry['catalogue_path']=str(path or '')
            try:
                data=json.loads(path.read_text(encoding='utf-8')) if path else {}
                tracks=data.get('tracks',[])
                if not isinstance(tracks,list):entry['error']='tracks_not_list'
                else:
                    entry['tracks']=len(tracks)
                    entry['usable_tracks']=sum(1 for t in tracks if isinstance(t,dict) and str(t.get('uri') or t.get('url') or '').startswith('content://'))
                    entry['scanning']=bool(data.get('scanning',False))
                    entry['complete']=bool(data.get('complete',not data.get('scanning',False)))
                    entry['reused']=int(data.get('reused',0) or 0)
            except FileNotFoundError:entry['error']='catalogue_not_found'
            except (OSError,ValueError,TypeError) as exc:entry['error']=type(exc).__name__
        found.append(entry)
    return {'provider':True,'server_enabled':bool(prefs.get('upnp_enabled',False)),
            'system_update_id':_system_update_id(),'libraries':found}


def _catalogues():
    """Only explicitly shared local SAF catalogues. Never rescan during Browse.

    The scanner publishes atomically while it progresses, so Browse can expose
    the latest snapshot without waiting for a full SAF pass.
    """
    p=_PROVIDER
    if p is None:return []
    try:libraries=p.load_local_prefs().get('libraries',[])
    except Exception as exc:
        print('[Virtuoso UPnP] read prefs:',repr(exc));return []
    out=[]
    for lib in libraries:
        if not isinstance(lib,dict) or not lib.get('share',False):continue
        uri=str(lib.get('uri') or '')
        if not uri:continue
        path=_catalogue_path(p,uri)
        try:
            data=json.loads(path.read_text(encoding='utf-8')) if path else {}
            tracks=[x for x in data.get('tracks',[]) if isinstance(x,dict) and str(x.get('uri') or x.get('url') or '').startswith('content://')]
        except (OSError,ValueError,TypeError) as exc:
            print('[Virtuoso UPnP] catalogue unavailable:',str(lib.get('name') or ''),type(exc).__name__)
            tracks=[]
        out.append((str(lib.get('name') or 'Bibliothèque locale'),tracks))
    return out

def _esc(s): return html.escape(str(s or ''),quote=True)


def _didl(entries):
    return ('<DIDL-Lite xmlns="urn:schemas-upnp-org:metadata-1-0/DIDL-Lite/" '
            'xmlns:dc="http://purl.org/dc/elements/1.1/" '
            'xmlns:upnp="urn:schemas-upnp-org:metadata-1-0/upnp/">'
            + ''.join(entries) + '</DIDL-Lite>')


def _cover_url(oid, track):
    # Artwork is served only when the image belongs to a track in a shared catalogue.
    path = str((track or {}).get('cover_path') or '')
    if not path or not Path(path).is_file():
        return ''
    return _url() + '/cover/' + urllib.parse.quote(str(oid), safe='')


def _container(oid, parent, title, n, track=None):
    art = _cover_url(oid, track)
    cover_tag = '<upnp:albumArtURI>%s</upnp:albumArtURI>' % _esc(art) if art else ''
    return ('<container id="%s" parentID="%s" restricted="1" childCount="%s">'
            '<dc:title>%s</dc:title><upnp:class>object.container.storageFolder</upnp:class>%s'
            '</container>') % (_esc(oid), _esc(parent), n, _esc(title), cover_tag)


def _positive_tag_number(value):
    """Safely read track/disc tags such as 03, 3/12 and 2/3."""
    match = re.match(r'^\s*(\d+)', str(value or ''))
    number = int(match.group(1)) if match else 0
    return number if 0 < number <= 9999 else 0


def _track_disc_numbers(track):
    """Use the same SAF catalogue track/disc fields as the local player.

    Legacy DXXX track tags are decoded only when the disc field is absent.
    """
    number = _positive_tag_number(track.get('track'))
    disc = _positive_tag_number(track.get('disc'))
    if disc == 0 and 1001 <= number <= 9999 and number % 1000:
        disc, number = divmod(number, 1000)
    return number, disc


def _dlna_duration(track):
    """Format SAF duration_ms as the UPnP res duration (HH:MM:SS).

    Never invent a duration for missing, invalid or zero-valued metadata.
    """
    try:
        millis = float(track.get('duration_ms') or 0)
        if not (0 < millis < 1e13):
            return ''
        seconds = int(millis / 1000 + 0.5)
    except (TypeError, ValueError, OverflowError):
        return ''
    hours, remainder = divmod(seconds, 3600)
    minutes, seconds = divmod(remainder, 60)
    return '%02d:%02d:%02d' % (hours, minutes, seconds)


def _item(oid, parent, t):
    name = t.get('title') or t.get('file_name') or 'Piste'
    fn = str(t.get('file_name') or name)
    mime = t.get('mime') or mimetypes.guess_type(fn)[0] or ('audio/flac' if fn.lower().endswith('.flac') else 'application/octet-stream')
    res = _url() + '/media/' + urllib.parse.quote(oid, safe='')
    aa = _person_values(t, 'albumartists', 'albumartist') or _person_values(t,'artists','artist')
    aa_tags = ''.join('<upnp:artist role="AlbumArtist">%s</upnp:artist>' % _esc(v) for v in aa)
    cover = _cover_url(oid, t)
    # UPnP clients use dc:date for chronological album navigation.
    date = str(t.get('date') or t.get('year') or '').strip()
    date_tag = '<dc:date>%s</dc:date>' % _esc(date) if date and date != '9999' else ''
    genre = str(t.get('genre') or '').strip()
    genre_tag = '<upnp:genre>%s</upnp:genre>' % _esc(genre) if genre else ''
    cover_tag = '<upnp:albumArtURI>%s</upnp:albumArtURI>' % _esc(cover) if cover else ''
    track_no, disc_no = _track_disc_numbers(t)
    track_tag = '<upnp:originalTrackNumber>%d</upnp:originalTrackNumber>' % track_no if track_no else ''
    # Disc number is an extension: clients which do not understand it can ignore it.
    disc_tag = '<upnp:discNumber>%d</upnp:discNumber>' % disc_no if disc_no else ''
    duration = _dlna_duration(t)
    duration_attr = ' duration="%s"' % duration if duration else ''
    return ('<item id="%s" parentID="%s" restricted="1">'
            '<dc:title>%s</dc:title><upnp:class>object.item.audioItem.musicTrack</upnp:class>'
            '<upnp:artist>%s</upnp:artist>%s<upnp:album>%s</upnp:album>%s%s%s%s%s'
            '<res%s protocolInfo="http-get:*:%s:*">%s</res></item>') % (
                _esc(oid), _esc(parent), _esc(name), _esc(t.get('artist')),
                aa_tags, _esc(t.get('album')), date_tag, genre_tag, cover_tag, track_tag, disc_tag, duration_attr, _esc(mime), _esc(res))


def _person_values(track, plural, singular):
    values = track.get(plural) or track.get(singular) or ''
    if isinstance(values, (list, tuple)):
        return [str(x).strip() for x in values if str(x).strip()]
    val = str(values).strip()
    return [val] if val else []


def _tree():
    """Create/reuse a browsable hierarchy from the latest SAF snapshot."""
    global _TREE_CACHE
    stamp=_catalogue_stamp()
    with _CACHE_LOCK:
        if _TREE_CACHE[0]==stamp and _TREE_CACHE[1] is not None:
            return _TREE_CACHE[1],_TREE_CACHE[2]
    nodes = {'0': {'parent': '-1', 'title': 'MPF3 Virtuoso', 'children': [], 'track': None, 'cover_track': None}}
    media = {}

    def node(parent, title, part):
        # Stable short IDs based on parent and casefolded grouping title.
        identity = parent + '\x1f' + part + '\x1f' + str(title).casefold()
        nid = 'c-' + hashlib.sha1(identity.encode('utf-8')).hexdigest()[:20]
        if nid not in nodes:
            nodes[nid] = {'parent': parent, 'title': title, 'children': [], 'track': None, 'cover_track': None}
            nodes[parent]['children'].append(nid)
        return nid

    def track_node(parent, track, gi, ti):
        tid = 't-%s-%s-%s' % (gi, ti, hashlib.sha1(parent.encode('utf-8')).hexdigest()[:12])
        nodes[tid] = {'parent': parent, 'title': track.get('title') or track.get('file_name') or 'Piste',
                      'children': [], 'track': track}
        nodes[parent]['children'].append(tid)
        # First available embedded artwork is the folder artwork.
        if track.get('cover_path') and Path(str(track.get('cover_path'))).is_file():
            # A stable existing album cover illustrates every enclosing container,
            # including the Artist and AlbumArtist folders (no network lookup).
            ancestor = parent
            while ancestor in nodes:
                if not nodes[ancestor].get('cover_track'):
                    nodes[ancestor]['cover_track'] = track
                ancestor = nodes[ancestor]['parent']
        media[tid] = track

    for gi, (name, tracks) in enumerate(_catalogues()):
        library = node('0', name, 'library:'+str(gi))
        artist_root = node(library, 'Artistes', 'artist_root')
        albumartist_root = node(library, 'Artistes de l’album', 'albumartist_root')
        album_root = node(library, 'Albums', 'album_root')
        all_root = node(library, 'Toutes les pistes', 'all_root')
        for ti, track in enumerate(tracks):
            album = str(track.get('album') or 'Album inconnu').strip()
            artists = _person_values(track, 'artists', 'artist') or ['Artiste inconnu']
            # Never substitute track ARTIST if ALBUMARTIST is explicitly present.
            albumartists = _person_values(track, 'albumartists', 'albumartist') or artists
            track_node(all_root, track, gi, ti)
            album_folder = node(album_root, album, 'album')
            track_node(album_folder, track, gi, ti)
            for artist in dict.fromkeys(artists):
                artist_folder = node(artist_root, artist, 'artist')
                artist_album = node(artist_folder, album, 'artist_album')
                track_node(artist_album, track, gi, ti)
            for person in dict.fromkeys(albumartists):
                aa_folder = node(albumartist_root, person, 'albumartist')
                aa_album = node(aa_folder, album, 'albumartist_album')
                track_node(aa_album, track, gi, ti)
    # Preserve physical CD/track order in every album container. Stable ties
    # keep catalogue order, and unknown track numbers follow numbered tracks.
    for entry in nodes.values():
        if entry.get('track') is not None or not entry['children']:
            continue
        if not all(nodes[c]['track'] is not None for c in entry['children']):
            continue
        entry['children'].sort(key=lambda cid: (
            _track_disc_numbers(nodes[cid]['track'])[1] or 1,
            _track_disc_numbers(nodes[cid]['track'])[0] or 10000))
    with _CACHE_LOCK:
        _TREE_CACHE=(stamp,nodes,media)
    return nodes, media


def _all():
    # Used by /media: IDs are the same as those returned by Browse.
    return [], _tree()[1]


def _browse(oid, flag, start, count):
    nodes, _ = _tree()
    target = nodes.get(str(oid))
    if target is None:
        return _didl([]), 0, 0
    if flag == 'BrowseMetadata':
        ids = [str(oid)]
    else:
        ids = target['children']
    total = len(ids)
    start = max(0, int(start or 0))
    count = max(0, int(count or 0))
    ids = ids[start:start+count] if count else ids[start:]
    entries = []
    for cid in ids:
        entry = nodes[cid]
        if entry['track'] is None:
            entries.append(_container(cid, entry['parent'], entry['title'], len(entry['children']), entry.get('cover_track')))
        else:
            entries.append(_item(cid, entry['parent'], entry['track']))
    return _didl(entries), len(entries), total


def _soap(action,params):
    if action=='Browse':
        result,n,total=_browse(params.get('ObjectID','0'),params.get('BrowseFlag','BrowseDirectChildren'),params.get('StartingIndex','0'),params.get('RequestedCount','0'))
        uid=_system_update_id();inner='<Result>%s</Result><NumberReturned>%d</NumberReturned><TotalMatches>%d</TotalMatches><UpdateID>%d</UpdateID>'%(_esc(result),n,total,uid)
        service=CD
    elif action in ('GetSystemUpdateID','GetSearchCapabilities','GetSortCapabilities'):
        inner={'GetSystemUpdateID':'<Id>%d</Id>'%_system_update_id(),'GetSearchCapabilities':'<SearchCaps></SearchCaps>','GetSortCapabilities':'<SortCaps></SortCaps>'}[action];service=CD
    elif action=='GetProtocolInfo':
        inner='<Source>http-get:*:audio/flac:*,http-get:*:audio/mpeg:*,http-get:*:audio/wav:*</Source><Sink></Sink>';service=CM
    else:return None
    return ('<?xml version="1.0" encoding="utf-8"?><s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/" s:encodingStyle="http://schemas.xmlsoap.org/soap/encoding/"><s:Body><u:%sResponse xmlns:u="%s">%s</u:%sResponse></s:Body></s:Envelope>'%(action,service,inner,action)).encode()


def _description():
    return ('<?xml version="1.0"?><root xmlns="urn:schemas-upnp-org:device-1-0"><specVersion><major>1</major><minor>0</minor></specVersion><URLBase>%s/</URLBase><device><deviceType>%s</deviceType><friendlyName>MPF3 Virtuoso - Bibliothèques locales</friendlyName><manufacturer>Fred BotAIro</manufacturer><modelName>Virtuoso 0.877</modelName><UDN>%s</UDN><serviceList>'
            '<service><serviceType>%s</serviceType><serviceId>urn:upnp-org:serviceId:ContentDirectory</serviceId><SCPDURL>/cd.xml</SCPDURL><controlURL>/cd/control</controlURL><eventSubURL>/cd/event</eventSubURL></service>'
            '<service><serviceType>%s</serviceType><serviceId>urn:upnp-org:serviceId:ConnectionManager</serviceId><SCPDURL>/cm.xml</SCPDURL><controlURL>/cm/control</controlURL><eventSubURL>/cm/event</eventSubURL></service>'
            '</serviceList></device></root>'%(_url(),DEVICE,UDN,CD,CM)).encode()


def _scpd(content=True):
    """UPnP 1.0 SCPD: describe every argument and its related state variable.

    Clients such as GUPnP reject GetSearchCapabilities when SearchCaps is
    present in SOAP but absent from this service description.
    """
    if content:
        specs = {
            'Browse': [('ObjectID','in','A_ARG_TYPE_ObjectID'),
                       ('BrowseFlag','in','A_ARG_TYPE_BrowseFlag'),
                       ('Filter','in','A_ARG_TYPE_Filter'),
                       ('StartingIndex','in','A_ARG_TYPE_Index'),
                       ('RequestedCount','in','A_ARG_TYPE_Count'),
                       ('SortCriteria','in','A_ARG_TYPE_SortCriteria'),
                       ('Result','out','A_ARG_TYPE_Result'),
                       ('NumberReturned','out','A_ARG_TYPE_Count'),
                       ('TotalMatches','out','A_ARG_TYPE_Count'),
                       ('UpdateID','out','A_ARG_TYPE_UpdateID')],
            'GetSystemUpdateID': [('Id','out','SystemUpdateID')],
            'GetSearchCapabilities': [('SearchCaps','out','SearchCapabilities')],
            'GetSortCapabilities': [('SortCaps','out','SortCapabilities')],
        }
        states = {
            'A_ARG_TYPE_ObjectID':'string', 'A_ARG_TYPE_BrowseFlag':'string',
            'A_ARG_TYPE_Filter':'string','A_ARG_TYPE_Index':'ui4',
            'A_ARG_TYPE_Count':'ui4','A_ARG_TYPE_SortCriteria':'string',
            'A_ARG_TYPE_Result':'string','A_ARG_TYPE_UpdateID':'ui4',
            'SystemUpdateID':'ui4','SearchCapabilities':'string',
            'SortCapabilities':'string',
        }
    else:
        specs={'GetProtocolInfo':[('Source','out','SourceProtocolInfo'),
                                  ('Sink','out','SinkProtocolInfo')]}
        states={'SourceProtocolInfo':'string','SinkProtocolInfo':'string'}
    actions=[]
    for action,args in specs.items():
        entries=''.join('<argument><name>%s</name><direction>%s</direction><relatedStateVariable>%s</relatedStateVariable></argument>'%(name,direction,var) for name,direction,var in args)
        actions.append('<action><name>%s</name><argumentList>%s</argumentList></action>'%(action,entries))
    variables=''.join('<stateVariable sendEvents="no"><name>%s</name><dataType>%s</dataType></stateVariable>'%(name,datatype) for name,datatype in states.items())
    return ('<?xml version="1.0"?><scpd xmlns="urn:schemas-upnp-org:service-1-0"><specVersion><major>1</major><minor>0</minor></specVersion><actionList>'+''.join(actions)+'</actionList><serviceStateTable>'+variables+'</serviceStateTable></scpd>').encode()


class Handler(http.server.BaseHTTPRequestHandler):
    protocol_version='HTTP/1.1'
    def log_message(self,*args):pass
    def _send(self,data,ctype='text/xml; charset="utf-8"',status=200,extra=None,head=False):
        self.send_response(status);self.send_header('Content-Type',ctype);self.send_header('Content-Length',str(len(data)))
        for k,v in (extra or {}).items():self.send_header(k,v)
        self.end_headers()
        if not head:self.wfile.write(data)
    def do_HEAD(self):self._get(head=True)
    def do_GET(self):self._get()
    def _get(self,head=False):
        path=urllib.parse.urlsplit(self.path).path
        if path=='/device.xml':return self._send(_description(),head=head)
        if path=='/status.json':
            info=_catalogue_diagnostics()
            return self._send(json.dumps(info,ensure_ascii=False).encode('utf-8'),'application/json; charset=utf-8',head=head)
        if path in ('/cd.xml','/cm.xml'):return self._send(_scpd(path=='/cd.xml'),head=head)
        if path.startswith('/cover/'):
            key=urllib.parse.unquote(path.rsplit('/',1)[-1])
            nodes, media = _tree()
            entry = nodes.get(key)
            item = media.get(key) if entry and entry.get('track') is not None else (entry or {}).get('cover_track')
            if not item: return self.send_error(404)
            cover = Path(str(item.get('cover_path') or ''))
            if not cover.is_file(): return self.send_error(404)
            try:
                data = cover.read_bytes()
                mime = 'image/png' if data.startswith(b'\x89PNG') else 'image/jpeg' if data.startswith(b'\xff\xd8') else 'application/octet-stream'
                return self._send(data,mime,head=head)
            except OSError: return self.send_error(404)
        if path.startswith('/media/'):
            key=path.split('/')[-1];items=_all()[1];item=items.get(key)
            if not item:return self.send_error(404)
            try:
                uri=str(item.get('uri') or item.get('url') or '')
                if not uri.startswith('content://'):return self.send_error(403)
                bridge=_PROVIDER._android_local_bridge()
                if bridge is None:return self.send_error(503)
                fp=Path(str(bridge.materializeContentUri(uri,str(item.get('file_name') or 'track.flac'))))
                if not fp.is_file():return self.send_error(404)
                size=fp.stat().st_size;begin=0;end=size-1;partial=False
                if self.headers.get('Range','').startswith('bytes='):
                    raw=self.headers['Range'][6:].split(',')[0];a,b=raw.split('-',1)
                    if a:begin=int(a);end=min(end,int(b)) if b else end
                    elif b:begin=max(0,size-int(b))
                    if begin>=size or begin>end:return self.send_error(416)
                    partial=True
                mime=mimetypes.guess_type(str(item.get('file_name') or fp.name))[0] or 'application/octet-stream'
                self.send_response(206 if partial else 200)
                self.send_header('Content-Type',mime);self.send_header('Content-Length',str(end-begin+1));self.send_header('Accept-Ranges','bytes')
                self.send_header('transferMode.dlna.org','Streaming')
                if partial:self.send_header('Content-Range',f'bytes {begin}-{end}/{size}')
                self.end_headers()
                if head:return
                with fp.open('rb') as f:
                    f.seek(begin);remaining=end-begin+1
                    while remaining:
                        block=f.read(min(131072,remaining))
                        if not block:break
                        self.wfile.write(block);remaining-=len(block)
            except (OSError,ValueError,Exception) as exc:
                print('[Virtuoso UPnP] media:',repr(exc))
                try:self.send_error(503)
                except OSError:pass
            return
        self.send_error(404)
    def do_POST(self):
        path=urllib.parse.urlsplit(self.path).path
        if path not in ('/cd/control','/cm/control'):return self.send_error(404)
        try:
            length=int(self.headers.get('Content-Length','0'))
            if length<0 or length>65536:return self.send_error(413)
            root=ET.fromstring(self.rfile.read(length))
            action_el=next((e for e in root.iter() if e.tag.rsplit('}',1)[-1] in ('Browse','GetSystemUpdateID','GetSearchCapabilities','GetSortCapabilities','GetProtocolInfo')),None)
            if action_el is None:return self.send_error(400)
            action=action_el.tag.rsplit('}',1)[-1];params={x.tag.rsplit('}',1)[-1]:x.text or '' for x in action_el}
            output=_soap(action,params)
            if output is None:return self.send_error(501)
            self._send(output)
        except (ET.ParseError,ValueError) as e:self.send_error(400,str(e))


def _notify(st,alive=True):
    ip=_local_ip()
    if ip=='127.0.0.1':return
    msg=('NOTIFY * HTTP/1.1\r\nHOST: 239.255.255.250:1900\r\nCACHE-CONTROL: max-age=1800\r\nLOCATION: %s/device.xml\r\nNT: %s\r\nNTS: ssdp:%s\r\nSERVER: Android/1.0 UPnP/1.0 MPF3/0.71\r\nUSN: %s::%s\r\n\r\n'%(_url(),st,'alive' if alive else 'byebye',UDN,st)).encode()
    sock=socket.socket(socket.AF_INET,socket.SOCK_DGRAM,socket.IPPROTO_UDP)
    try:sock.setsockopt(socket.IPPROTO_IP,socket.IP_MULTICAST_TTL,2);sock.sendto(msg,('239.255.255.250',1900))
    finally:sock.close()


def _ssdp():
    sock=socket.socket(socket.AF_INET,socket.SOCK_DGRAM,socket.IPPROTO_UDP)
    try:
        sock.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)
        sock.bind(('',1900))
        sock.setsockopt(socket.IPPROTO_IP,socket.IP_ADD_MEMBERSHIP,struct.pack('4s4s',socket.inet_aton('239.255.255.250'),socket.inet_aton('0.0.0.0')))
        sock.settimeout(2)
        last=0
        while _RUNNING:
            if time.monotonic()-last>900:
                for st in (UDN,DEVICE,CD,CM):_notify(st)
                last=time.monotonic()
            try:data,remote=sock.recvfrom(8192)
            except socket.timeout:continue
            msg=data.decode('utf-8','replace').lower()
            if not msg.startswith('m-search ') or 'ssdp:discover' not in msg:continue
            sts=(UDN,DEVICE,CD,CM)
            for st in sts:
                if ('st: ssdp:all' not in msg and 'st: '+st.lower() not in msg):continue
                response=('HTTP/1.1 200 OK\r\nCACHE-CONTROL: max-age=1800\r\nEXT:\r\nLOCATION: %s/device.xml\r\nSERVER: Android/1.0 UPnP/1.0 MPF3/0.71\r\nST: %s\r\nUSN: %s::%s\r\n\r\n'%(_url(),st,UDN,st)).encode()
                sock.sendto(response,remote)
    except OSError as e:print('[Virtuoso UPnP] SSDP unavailable:',repr(e))
    finally:sock.close()


def start(provider):
    global _RUNNING,_HTTP,_PROVIDER
    with _LOCK:
        if _RUNNING:return True
        _PROVIDER=provider
        try:_HTTP=http.server.ThreadingHTTPServer(('0.0.0.0',PORT),Handler)
        except OSError as e:print('[Virtuoso UPnP] HTTP unavailable:',repr(e));return False
        _RUNNING=True
        threading.Thread(target=_HTTP.serve_forever,name='virtuoso-dlna-http',daemon=True).start()
        threading.Thread(target=_ssdp,name='virtuoso-dlna-ssdp',daemon=True).start()
        return True


def stop():
    global _RUNNING,_HTTP
    with _LOCK:
        if not _RUNNING:return True
        _RUNNING=False
        try:
            for st in (UDN,DEVICE,CD,CM):_notify(st,False)
        except OSError:pass
        http=_HTTP;_HTTP=None
    if http is not None:
        http.shutdown();http.server_close()
    return True
