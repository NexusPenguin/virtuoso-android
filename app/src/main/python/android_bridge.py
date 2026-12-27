"""Lifecycle bridge between the Android activity and MP3F Beta5.10."""

from __future__ import annotations

import http.server
import threading

import fredplayer_beta510 as mp3f


_LOCK = threading.RLock()
_SERVER: http.server.ThreadingHTTPServer | None = None


def _thread(target, name: str) -> None:
    threading.Thread(target=target, name=name, daemon=True).start()


def _web_url() -> str:
    state = mp3f.STATE
    # The home screen depends on the selected *music source*, not on
    # the presence of a separate UPnP renderer. Android is a valid output.
    source_type = state.get("source_type")
    source_ready = bool(
        (source_type == "local" and state.get("local_tree_uri"))
        or (source_type == "smb" and state.get("smb_server") and state.get("smb_share"))
        or (source_type == "upnp" and state.get("upnp_selected_server"))
    )
    path = "/" if source_ready else "/upnp"
    return f"http://127.0.0.1:{state['port']}{path}"


def start_server(ca_ip: str = "") -> str:
    """Start MP3F once per Android process and return the local WebView URL."""
    global _SERVER
    with _LOCK:
        if _SERVER is not None:
            return _web_url()

        state = mp3f.STATE
        state["ca_ip"] = ca_ip
        state["active_source_key"] = ("server:" + ca_ip) if ca_ip else ""
        state["active_source_name"] = ca_ip if ca_ip else "Aucune bibliothèque sélectionnée"
        state["resume_ahead"] = 120.0
        state["initial_buffer_mib"] = 8.0
        state["nav_buffer_mib"] = 4.0
        state["running"] = True

        # Restore previous choices before touching the network. On a fresh
        # installation both values are absent, so the WebView will open the
        # Sources & sorties audio page while discovery runs in the background.
        mp3f.restore_upnp_selection()
        # Respect the independent source preference added in APK_064.
        # Never prefer SMB or local merely because their old prefs exist.
        source_restored = mp3f.restore_persisted_library_selection()
        selected_renderer = state.get("upnp_selected_renderer") or {}
        if selected_renderer.get("ip"):
            state["ca_ip"] = selected_renderer["ip"]
        state["renderer_name"] = (
            selected_renderer.get("name")
            or mp3f.discover_renderer_name(state["ca_ip"])
        )
        state["artist_cover_cache"] = mp3f.load_artist_cover_cache()
        mp3f.active_artist_thumb_dir().mkdir(parents=True, exist_ok=True)
        if not source_restored:
            mp3f.load_library_index()

        _SERVER = http.server.ThreadingHTTPServer(
            ("0.0.0.0", mp3f.FREDPLAYER_PORT), mp3f.Handler
        )
        state["port"] = mp3f.FREDPLAYER_PORT

        _thread(_SERVER.serve_forever, "mp3f-http")
        _thread(mp3f.rolling_prefetch_monitor, "mp3f-prefetch")
        _thread(mp3f.library_background_monitor, "mp3f-library")
        _thread(mp3f.scan_upnp_devices, "mp3f-upnp")
        # Experimental DLNA MediaServer, independent of output renderer.
        # Publishes only SAF local libraries already authorised by the user.
        try:
            import virtuoso_media_server
            mp3f._sync_virtuoso_server()
        except Exception as e:
            print('[Virtuoso UPnP] démarrage impossible:', repr(e))

        # UPnP MediaRenderer: use the engine selected on this device.
        # The controller never chooses the DAC engine in this stage.
        try:
            from java import jclass
            import virtuoso_media_renderer
            bridge = jclass('fr.fredbottaro.ultimateaudio.AndroidAudioBridge')
            def take_over_local_usb():
                # Stop local monitors and invalidate any old Stitch preparation.
                # The renderer's USB transport stops/releases the actual DAC.
                mp3f.STATE['external_takeover']=False
                mp3f.relinquish_local_playback()
                mp3f.STATE['generation']+=1
                mp3f.STATE['gapless_prepare_token']=mp3f.STATE.get('gapless_prepare_token',0)+1
                mp3f.STATE['session']=None
                mp3f.STATE['stopped']=True
                mp3f._android_gapless_keepalive(False)
            virtuoso_media_renderer.configure_usb_transport(
                lambda: state.get('audio_engine')=='virtuoso' and state.get('audio_output')=='android',
                mp3f._usb_engine_class, take_over_local_usb)
            if not virtuoso_media_renderer.start(bridge):
                print('[Virtuoso Renderer] démarrage impossible (port 9200)')
        except Exception as e:
            print('[Virtuoso Renderer] démarrage impossible:', repr(e))

        print(
            f"[Android] MP3F {mp3f.VERSION} prêt sur "
            f"http://127.0.0.1:{state['port']}/"
        )
        return _web_url()


def set_local_library(uri: str, name: str = "Bibliothèque locale") -> bool:
    """Called by the Android folder picker after SAF permission is granted."""
    return bool(mp3f.set_local_library(uri, name))
