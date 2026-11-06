"""Persistent, per-installation UPnP device identities.

Renderer and MediaServer are separate UPnP devices, each with a stable UUID.
The application data directory is private to each Android installation.
"""
import os
from pathlib import Path
import uuid


def device_uuid(role, directory=None):
    if role not in ('renderer', 'server'):
        raise ValueError('Unknown UPnP device role')
    root = Path(directory) if directory is not None else Path.home() / '.fredplayer'
    root.mkdir(parents=True, exist_ok=True)
    path = root / ('upnp_' + role + '_uuid.txt')
    try:
        existing = uuid.UUID(path.read_text(encoding='ascii').strip())
        if existing.version == 4:
            return str(existing)
    except (OSError, ValueError, UnicodeError):
        pass
    # Exclusive creation avoids two concurrent initializers choosing different IDs.
    # A partial file caused by an interrupted first write is repaired on next launch.
    candidate = str(uuid.uuid4())
    try:
        with path.open('x', encoding='ascii') as out:
            os.chmod(path, 0o600)
            out.write(candidate + '\n')
    except FileExistsError:
        try:
            return str(uuid.UUID(path.read_text(encoding='ascii').strip()))
        except (OSError, ValueError, UnicodeError):
            pass
    else:
        return candidate
    # Recover corrupt persisted identity while preserving it for subsequent launches.
    temp = path.with_name(path.name + '.' + str(os.getpid()) + '.tmp')
    temp.write_text(candidate + '\n', encoding='ascii')
    os.replace(temp, path)
    return candidate
