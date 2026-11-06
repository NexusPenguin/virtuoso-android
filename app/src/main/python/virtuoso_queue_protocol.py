"""Virtuoso Queue Protocol v1: independent queue state and authenticated commands.

The module deliberately exposes no HTTP listener or unauthenticated control endpoint.
An Android-specific pairing UI and transport adapter must be connected before use.
"""
import copy
import hashlib
import hmac
import secrets
import threading

PROTOCOL_MAJOR = 1
MAX_TRACKS = 10000

class QueueError(ValueError):
    pass

class QueueState:
    def __init__(self):
        self.lock = threading.RLock()
        self.tracks = []
        self.index = -1
        self.revision = 0
        self.controller = None

    @staticmethod
    def _validate(tracks):
        if not isinstance(tracks, list) or len(tracks) > MAX_TRACKS:
            raise QueueError('Invalid playlist size')
        checked = []
        for item in tracks:
            if not isinstance(item, dict):
                raise QueueError('Invalid track entry')
            url = item.get('uri', '')
            if not isinstance(url, str) or not url.startswith(('http://', 'https://')):
                raise QueueError('Playlist requires an HTTP(S) track URI')
            checked.append({key:str(item.get(key, ''))[:8192 if key in ('uri', 'metadata') else 1024]
                            for key in ('uri','title','artist','album','art','metadata','duration')})
        return checked

    def replace(self, tracks, index, expected_revision=None, controller=None):
        checked = self._validate(tracks)
        if checked and (not isinstance(index,int) or not 0 <= index < len(checked)):
            raise QueueError('Invalid current track index')
        if not checked and index != -1:
            raise QueueError('Empty queue requires index -1')
        with self.lock:
            if expected_revision is not None and expected_revision != self.revision:
                raise QueueError('Queue changed: refresh and retry')
            self.tracks = checked
            self.index = index
            self.controller = controller
            self.revision += 1
            return self.snapshot()

    def snapshot(self):
        with self.lock:
            return dict(protocol=PROTOCOL_MAJOR, revision=self.revision,
                        index=self.index, count=len(self.tracks),
                        tracks=copy.deepcopy(self.tracks))

    def navigate(self, delta, expected_revision=None):
        if delta not in (-1, 1):
            raise QueueError('Expected direction -1 or +1')
        with self.lock:
            if expected_revision is not None and expected_revision != self.revision:
                raise QueueError('Queue changed: refresh and retry')
            target = self.index + delta
            if not 0 <= target < len(self.tracks):
                raise QueueError('No track in the requested direction')
            self.index = target
            self.revision += 1
            return copy.deepcopy(self.tracks[target]), self.snapshot()

class PairingRegistry:
    """In-memory authorization engine; Android adapter must persist *hashes* securely.

    An external controller may only be trusted after explicit approval on the renderer.
    """
    def __init__(self):
        self.lock = threading.RLock()
        self._pending = {}
        self._allowed = {}

    def request(self, device_id, display_name):
        if not isinstance(device_id,str) or not 1 <= len(device_id) <= 128:
            raise QueueError('Invalid controller identifier')
        with self.lock:
            request_id = secrets.token_urlsafe(24)
            self._pending[request_id] = (device_id, str(display_name)[:100])
            return request_id

    def approve(self, request_id):
        """Call exclusively after on-screen confirmation on the renderer."""
        with self.lock:
            device_id, name = self._pending.pop(request_id)
            token = secrets.token_urlsafe(32)
            self._allowed[device_id] = (name, hashlib.sha256(token.encode()).digest())
            return token

    def authenticate(self, device_id, token):
        with self.lock:
            saved = self._allowed.get(device_id)
            digest = hashlib.sha256(str(token).encode()).digest()
            return bool(saved and hmac.compare_digest(saved[1], digest))

    def revoke(self, device_id):
        with self.lock:
            self._allowed.pop(device_id, None)
            for req,(did,_) in list(self._pending.items()):
                if did == device_id:
                    self._pending.pop(req,None)

    def allowed_devices(self):
        with self.lock:
            return [{'id': key, 'name': value[0]} for key,value in self._allowed.items()]
