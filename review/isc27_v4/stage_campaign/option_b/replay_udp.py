"""Feed NOAA's rejected frames and an unknown frame into the real C ring callback."""
from pathlib import Path
import re
import subprocess
import tarfile
import tempfile

root = Path(__file__).resolve().parents[4]
sensor = root / "src/ambit/sensors/network"
source = (sensor / "network_connect_qualification_collector_v01.c").read_text()
archive = Path(__file__).parent.parent / "rehearsal/review_a1/evidence/a1noaa/white-lion-login-evidence.tar.gz"
with tarfile.open(archive) as handle:
    stderr = handle.extractfile("replay/network-connect/collector.stderr").read()
frames = [bytes.fromhex(raw.decode()) for raw in re.findall(rb"rejected_record_hex=([0-9a-f]+)", stderr)]
assert len(frames) == 2 and all(len(f) == 352 for f in frames)
with tempfile.TemporaryDirectory() as tmp:
    path = Path(tmp)
    (path / "frames").write_bytes(b"".join(frames))
    program = """
#include <stdio.h>
#include <assert.h>
#include <string.h>
#include "network_socket_operation_abi_v03.h"
typedef uint8_t ambit_collector_u8;
typedef uint16_t ambit_collector_u16;
#define AMBIT_NETWORK_SOCKET_SHUTDOWN_COLLECTOR_V03 1
#define AMBIT_COLLECTOR_RECORD ambit_network_socket_operation_record_v03
#define AMBIT_COLLECTOR_ABI 3U
#define AMBIT_COLLECTOR_NAME "network-connect"
#define AMBIT_COLLECTOR_RECORD_TYPE 1U
struct output_state {int descriptor; unsigned records_received, records_written, abi_records_rejected, write_failures;};
static int write_all(int fd,const void *data,size_t size){(void)fd;(void)data;(void)size;return 0;}
""" + source[source.index("static int zero_tail("):source.index("static int map_fd(")] + """
int main(void){
    struct output_state out={0};
    struct AMBIT_COLLECTOR_RECORD frame;
    assert(fread(&frame,1,sizeof frame,stdin)==sizeof frame);
    assert(receive_record(&out,&frame,sizeof frame)==0);
    frame.abi_version=99;
    assert(receive_record(&out,&frame,sizeof frame)==0);
    assert(fread(&frame,1,sizeof frame,stdin)==sizeof frame);
    assert(receive_record(&out,&frame,sizeof frame)==0);
    assert(out.records_received==3 && out.abi_records_rejected==1 && out.records_written==2);
    puts("2 retained UDP connects written; intervening unknown ABI counted as one gap; subsequent callback delivered");
    return 0;
}
"""
    (path/"test.c").write_text(program)
    subprocess.run(["cc","-Wall","-Wextra","-Werror","-pedantic","-std=c11","-I",str(sensor),
                    str(path/"test.c"),"-o",str(path/"test")],check=True)
    with (path/"frames").open("rb") as stream:
        subprocess.run([str(path/"test")],stdin=stream,check=True)
