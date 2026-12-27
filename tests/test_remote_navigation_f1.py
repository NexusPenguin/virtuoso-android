"""F1: controller/renderer queue navigation, with simulated audio engines."""
import unittest
from unittest.mock import patch

import fredplayer_beta510 as app
from test_remote_bitperfect import Native
from test_renderer_queue_v1 import FakeBridge, r


class RemoteNavigationF1(unittest.TestCase):
    def setUp(self):
        self.host = '192.0.2.55'
        self.items = [{'url': f'http://server/{i}.flac', 'title': f'Track {i}'}
                      for i in range(4)]
        self.tracks = [{'uri': item['url'], 'title': f'Track {i}', 'duration': '60'}
                       for i, item in enumerate(self.items)]
        self.bridge = FakeBridge()
        self.bridge.getContext = lambda: 'context'
        self.native = Native()
        self.usb = False
        renderer = patch.multiple(
            r, _BRIDGE=self.bridge, _QUEUE=r.QueueState(), _PAIRS=r.PairingRegistry(),
            _URI='', _META='', _NEXT_URI='', _NEXT_META='', _QUEUE_ACTIVE=False,
            _QUEUE_END_HANDLED=False, _USB_REMOTE=False, _USB_FULL_QUEUE=False,
            _USB_SELECTED=lambda: self.usb, _USB_ENGINE=lambda: self.native,
            _USB_TAKEOVER=lambda: None, _USB_DISPLAY_TRACKS=[])
        renderer.start()
        self.addCleanup(renderer.stop)
        self.token = r._PAIRS.approve(r._PAIRS.request('phone', 'Phone'))
        state = patch.dict(app.STATE, {
            'vq_active_host': self.host, 'audio_output': 'renderer',
            'audio_engine': 'android', 'mode': 'normal', 'items': self.items,
            'normal_index': 1, 'selected_index': 1, 'session': None, 'stopped': False})
        state.start()
        self.addCleanup(state.stop)
        self.credentials = self.mock('_vq_credentials', return_value={
            'device_id': 'phone', 'tokens': {self.host: self.token}})
        self.request = self.mock('_vq_request', side_effect=self.dispatch)
        self.real_start = app.start_normal
        self.start = self.mock('start_normal')
        self.soap = self.mock('avsoap')
        self.replace = self.mock('_vq_try_queue')

    def mock(self, name, **kwargs):
        p = patch.object(app, name, **kwargs)
        m = p.start()
        self.addCleanup(p.stop)
        return m

    def dispatch(self, url, payload, headers, timeout):
        self.assertEqual(url, f'http://{self.host}:9200/virtuoso/queue/v1/command')
        return r._queue_dispatch(payload, headers['X-Virtuoso-Device'],
                                 headers['X-Virtuoso-Token'])

    def cmd(self, action, **kwargs):
        return r._queue_dispatch({'action': action, **kwargs}, 'phone', self.token)

    def launch(self, index, usb):
        self.usb = usb
        self.cmd('queue.replace', tracks=self.tracks, index=index)
        if usb:
            self.native.status.update(message='PLAYING', rate_hz=44100, bits=16)

    def assert_navigation(self, delta, expected_index):
        self.request.reset_mock()
        app.navigate(delta)
        action = 'queue.next' if delta == 1 else 'queue.previous'
        self.request.assert_called_once_with(
            f'http://{self.host}:9200/virtuoso/queue/v1/command',
            {'action': action},
            {'X-Virtuoso-Device': 'phone', 'X-Virtuoso-Token': self.token}, timeout=4)
        self.start.assert_not_called()
        self.replace.assert_not_called()
        self.soap.assert_not_called()
        state = self.cmd('queue.state')
        self.assertEqual(state['index'], expected_index)
        self.assertEqual(state['count'], len(self.tracks))
        self.assertEqual(state['current_uri'], self.tracks[expected_index]['uri'])
        self.assertEqual([t['uri'] for t in state['tracks']],
                         [t['uri'] for t in self.tracks])
        self.assertEqual(app.STATE['normal_index'], 1)
        if self.usb:
            self.assertEqual(len(self.native.starts), 1)
            self.assertFalse(any(isinstance(c, tuple) and c[0] == 'play'
                                 for c in self.bridge.calls))
        else:
            self.assertEqual(self.native.starts, [])
            self.assertEqual(self.bridge.uri, state['current_uri'])

    def test_previous_stale_index_android(self):
        self.launch(2, usb=False)
        self.assert_navigation(-1, 1)

    def test_previous_stale_index_bitperfect(self):
        self.launch(2, usb=True)
        self.assert_navigation(-1, 1)

    def test_next_after_renderer_advance_android(self):
        self.launch(1, usb=False)
        r._queue_move(1)  # Same operation as the end-of-track monitor.
        self.assert_navigation(1, 3)

    def test_next_after_renderer_advance_bitperfect(self):
        self.launch(1, usb=True)
        self.native.status['index'] = 2  # Native worker has advanced independently.
        self.assert_navigation(1, 3)

    def test_next_with_stale_local_last_index(self):
        self.launch(1, usb=False)
        app.STATE['items'] = self.items[:2]
        self.assert_navigation(1, 2)

    def test_repeated_actions_one_command_each(self):
        self.launch(2, usb=True)
        self.assert_navigation(-1, 1)
        self.assert_navigation(1, 2)
        self.assert_navigation(1, 3)
        self.assert_navigation(-1, 2)

    def test_failed_request_no_fallback(self):
        self.request.side_effect = TimeoutError('timeout')
        with self.assertRaisesRegex(RuntimeError, 'timeout'):
            app.navigate(1)
        self.request.assert_called_once()
        self.start.assert_not_called()
        self.replace.assert_not_called()
        self.soap.assert_not_called()

    def test_missing_token_no_fallback(self):
        self.credentials.return_value = {'device_id': 'phone', 'tokens': {}}
        with self.assertRaises(RuntimeError):
            app.navigate(-1)
        self.request.assert_not_called()
        self.start.assert_not_called()
        self.replace.assert_not_called()
        self.soap.assert_not_called()

    def test_renderer_refuses_boundary_no_fallback(self):
        self.launch(0, usb=False)
        with self.assertRaises(RuntimeError):
            app.navigate(-1)
        self.request.assert_called_once()
        self.start.assert_not_called()
        self.replace.assert_not_called()
        self.soap.assert_not_called()

    def test_legacy_soap_navigation(self):
        app.STATE['vq_active_host'] = None
        self.replace.return_value = False
        self.start.side_effect = self.real_start
        with patch.object(app, '_android_gapless_keepalive'), \
                patch.object(app, 'ensure_track_meta'), \
                patch.object(app, 'item_didl', return_value=''), \
                patch.object(app.time, 'sleep'), \
                patch.object(app.threading, 'Thread') as monitor:
            app.navigate(1)
        self.start.assert_called_once_with(2)
        self.replace.assert_called_once_with(2)
        self.assertEqual([c.args[0] for c in self.soap.call_args_list],
                         ['Stop', 'SetAVTransportURI', 'Play'])
        self.assertIn(self.items[2]['url'], self.soap.call_args_list[1].args[1])
        self.assertEqual(app.STATE['normal_index'], 2)
        monitor.return_value.start.assert_called_once()
        self.request.assert_not_called()

    def test_zero_and_invalid_delta_no_request(self):
        app.navigate(0)
        with self.assertRaises(RuntimeError):
            app.navigate(2)
        self.request.assert_not_called()
        self.start.assert_not_called()
        self.replace.assert_not_called()
        self.soap.assert_not_called()

    def test_local_android_navigation(self):
        app.STATE['audio_output'] = 'android'
        app.navigate(-1)
        self.start.assert_called_once_with(0)
        self.request.assert_not_called()

    def test_local_bitperfect_navigation(self):
        app.STATE.update(audio_output='android', audio_engine='virtuoso')
        with patch.object(app, '_usb_engine_class', return_value=self.native):
            app.navigate(1)
        self.assertEqual(self.native.status['index'], 1)
        self.start.assert_not_called()
        self.request.assert_not_called()

    def test_remote_stitch_navigation(self):
        app.STATE.update(mode='gapless', vq_active_host=None)
        with patch.object(app, 'current_logical_index', return_value=1), \
                patch.object(app, 'next_ready', return_value=True), \
                patch.object(app, 'start_gapless') as gapless:
            app.navigate(1)
        gapless.assert_called_once_with(2, True)
        self.request.assert_not_called()
        self.start.assert_not_called()

    def test_stitch_not_redirected_with_old_queue_host(self):
        app.STATE['mode'] = 'gapless'
        with patch.object(app, 'current_logical_index', return_value=1), \
                patch.object(app, 'next_ready', return_value=False), \
                patch.object(app, 'start_gapless') as gapless:
            with self.assertRaisesRegex(RuntimeError, 'NEXT_NOT_READY'):
                app.navigate(1)
        gapless.assert_not_called()
        self.request.assert_not_called()

    def test_local_usb_stitch_navigation(self):
        app.STATE.update(mode='gapless', audio_output='android', audio_engine='virtuoso')
        with patch.object(app, 'current_logical_index', return_value=1), \
                patch.object(app, 'start_track') as track:
            app.navigate(-1)
        track.assert_called_once_with(0)
        self.request.assert_not_called()

    def check_transport(self, usb):
        self.launch(2, usb)
        app.playpause_ca()
        self.assertEqual(self.cmd('queue.state')['transport'], 'PAUSED_PLAYBACK')
        app.playpause_ca()
        self.assertEqual(self.cmd('queue.state')['transport'], 'PLAYING')
        self.assertEqual([c.args[1] for c in self.request.call_args_list], [
            {'action': 'queue.state'}, {'action': 'transport.pause'},
            {'action': 'queue.state'}, {'action': 'transport.play'}])
        self.soap.side_effect = lambda action, body: r._action('AVTransport', action, {})
        with patch.object(app, '_android_gapless_keepalive'), \
                patch.object(app, '_purge_smb_stream_cache'):
            app.hard_stop()
        self.soap.assert_called_once_with('Stop', '<InstanceID>0</InstanceID>')
        self.assertTrue(app.STATE['stopped'])
        self.assertEqual(self.cmd('queue.state')['transport'], 'STOPPED')
        self.start.assert_not_called()
        self.replace.assert_not_called()

    def test_existing_transport_android(self):
        self.check_transport(False)

    def test_existing_transport_bitperfect(self):
        self.check_transport(True)


if __name__ == '__main__':
    unittest.main()
