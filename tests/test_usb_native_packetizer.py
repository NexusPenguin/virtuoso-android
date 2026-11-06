from pathlib import Path
import subprocess, tempfile
SRC = Path(__file__).resolve().parents[1] / 'app/src/main/cpp'
def test_native_schedule():
    code = r"""#include <cassert>
#include <cstdint>
#include "pcm_packetizer.h"
int main() {
 int64_t a=0; long sum=0; int n176=0,n180=0;
 for(int i=0;i<1000;i++){int frames=vf_packet_frames(44100,1000,&a);int bytes=frames*4;sum+=bytes;if(bytes==176)n176++;else if(bytes==180)n180++;else return 2;}
 assert(sum==176400);assert(n176==900 && n180==100);assert(a==0);
 a=0;sum=0;
 for(int i=0;i<8000;i++)sum+=vf_packet_frames(44100,8000,&a);
 assert(sum==44100);return 0;
}"""
    with tempfile.TemporaryDirectory() as d:
        source = Path(d)/'test.cpp';exe=Path(d)/'test';source.write_text(code)
        subprocess.run(['c++','-std=c++17','-I',str(SRC),str(source),'-o',str(exe)],check=True)
        subprocess.run([str(exe)],check=True)
