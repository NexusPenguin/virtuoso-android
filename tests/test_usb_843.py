from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
N=(ROOT/'app/src/main/cpp/usb_iso_engine.cpp').read_text()

def test_no_legacy_six_frame_limit():
    assert 'samples<5||samples>6' not in N
    assert 'samples>maxFramesPerMicroframe' in N

def test_dynamic_iso_buffer_allocation():
    assert 'const int maxFramesPerMicroframe=(rate+7999)/8000;' in N
    assert 'const int bytesPerMicroframe=maxFramesPerMicroframe*8;' in N
    assert 'ring.push_back(new Slot(bytesPerMicroframe));' in N

def test_packet_budget_at_each_rate():
    for rate in (44100,48000,88200,96000,192000):
        maximum=(rate+7999)//8000
        assert maximum*8<=776
        for tick in range(8000):
            samples=(tick+1)*rate//8000-tick*rate//8000
            assert 0<=samples<=maximum
            assert samples*8<=maximum*8
