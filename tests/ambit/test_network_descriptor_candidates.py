"""Actual production C functions separate candidates from socket admission."""
from pathlib import Path
import subprocess

from tests.ambit.test_network_socket_endpoint_replacement import function


def test_unverified_descriptor_never_enters_socket_drain_cohort(tmp_path):
    sensor=Path(__file__).resolve().parents[2]/'src/ambit/sensors/network'
    source=(sensor/'network_socket_transfer_v03.bpf.c').read_text()
    helpers='\n'.join(function(source,n) for n in (
        'begin_descriptor_transfer','remember_message_socket','remember_descriptor_socket','finish_transfer'))
    helpers+='\nint on_descriptor_candidate_exit_v03('+source.split('int on_descriptor_candidate_exit_v03(',1)[1].split('\n}',1)[0]+'\n}'
    program=r'''
#include <assert.h>
#include <stdint.h>
#include <string.h>
#undef __always_inline
#define __always_inline inline
#define BPF_ANY 0
#define OP_SEND_V03 5U
#define OP_RECEIVE_V03 6U
typedef uint32_t ambit_netop3_u32;
typedef uint16_t ambit_netop3_u16;
typedef int32_t ambit_netop3_i32;
struct endpoint_v03 { uint32_t family; };
struct pending_v03 { int socket_fd; unsigned comm_length,descriptor_io_candidate; uint16_t operation; struct endpoint_v03 remote; };
struct trace_event_raw_sys_enter { uint64_t args[6]; };
struct trace_event_raw_sys_exit { long ret; };
struct socket { void *sk; };
struct file { struct socket *socket; };
struct kiocb { struct file *ki_filp; };
struct ambit_network_socket_operation_counters_v03 { unsigned pending_update_failures,entry_capture_failures; };
static struct pending_v03 scratch,candidate,admitted;
static struct ambit_network_socket_operation_counters_v03 count;
static int have_candidate,have_admitted,have_detail,force_update_failure;
static int ambit_netop3_descriptor_candidates,ambit_netop3_lifecycle_pending,ambit_netop3_lifecycle_details;
static int matched(void) { return 1; }
static uint64_t bpf_get_current_pid_tgid(void) { return 55; }
static struct ambit_network_socket_operation_counters_v03 *counts(void) { return &count; }
static struct pending_v03 *new_pending(uint16_t op,int32_t fd) {
 memset(&scratch,0,sizeof(scratch)); scratch.socket_fd=fd;scratch.operation=op;scratch.comm_length=1;return &scratch;
}
static void *bpf_map_lookup_elem(void *map,const void *key) {
 assert(*(const uint32_t *)key==55);
 if(map==&ambit_netop3_descriptor_candidates) return have_candidate?&candidate:0;
 assert(map==&ambit_netop3_lifecycle_pending);return have_admitted?&admitted:0;
}
static int bpf_map_delete_elem(void *map,const void *key) {
 assert(*(const uint32_t *)key==55);
 if(map==&ambit_netop3_descriptor_candidates) have_candidate=0;
 else if(map==&ambit_netop3_lifecycle_pending) have_admitted=0;
 else { assert(map==&ambit_netop3_lifecycle_details);have_detail=0; }
 return 0;
}
static int bpf_map_update_elem(void *map,const void *key,const void *value,int flags) {
 assert(*(const uint32_t *)key==55 && flags==BPF_ANY);
 if(force_update_failure) return -12;
 if(map==&ambit_netop3_descriptor_candidates) { candidate=*(const struct pending_v03 *)value;have_candidate=1; }
 else { assert(map==&ambit_netop3_lifecycle_pending);admitted=*(const struct pending_v03 *)value;have_admitted=1; }
 return 0;
}
static struct socket *bpf_sock_from_file(struct file *file) { return file->socket; }
static int remember_detail(struct socket *socket) { assert(have_admitted && socket!=0);have_detail=1;return 0; }
static int emit(struct trace_event_raw_sys_exit *context) {
 (void)context; if(have_admitted) assert(have_detail);have_admitted=have_detail=0;return 0;
}
''' + helpers + r'''
int main(void) {
 struct trace_event_raw_sys_enter entry={{9}};
 struct trace_event_raw_sys_exit exit={1};
 struct socket socket={.sk=&entry};struct file file={.socket=&socket};struct kiocb io={.ki_filp=&file};
 /* Pipe/NFS candidates must neither hold the network drain nor acquire
  * socket identity from incidental kernel message activity on the thread. */
 begin_descriptor_transfer(&entry,OP_RECEIVE_V03);
 assert(have_candidate && !have_admitted && !have_detail);
 remember_message_socket(&socket);assert(!have_admitted && !have_detail);
 finish_transfer(&exit);assert(!have_candidate && !have_admitted);
 /* A real socket file-operation hook moves the same candidate to the
  * admitted map, where the existing strict bounded drain still sees it. */
 begin_descriptor_transfer(&entry,OP_RECEIVE_V03);
 remember_descriptor_socket(&io,OP_SEND_V03);assert(!have_admitted);
 remember_descriptor_socket(&io,OP_RECEIVE_V03);
 assert(!have_candidate && have_admitted && have_detail);
 remember_message_socket(&socket);assert(have_detail);
 finish_transfer(&exit);assert(!have_candidate && !have_admitted && !have_detail);
 /* Lost candidate/admission writes remain errors, never a clean shortcut. */
 force_update_failure=1;begin_descriptor_transfer(&entry,OP_SEND_V03);
 assert(count.pending_update_failures>0);
 force_update_failure=0;begin_descriptor_transfer(&entry,OP_SEND_V03);
 force_update_failure=1;remember_descriptor_socket(&io,OP_SEND_V03);
 assert(count.pending_update_failures>1 && !have_admitted);
 have_admitted=have_detail=1;
 on_descriptor_candidate_exit_v03(0);
 assert(!have_candidate && have_admitted && have_detail);
 return 0;
}
'''
    code=tmp_path/'candidates.c';code.write_text(program)
    binary=tmp_path/'candidates'
    subprocess.run(['cc','-std=c11','-Wall','-Wextra','-Werror','-pedantic',str(code),'-o',str(binary)],check=True)
    subprocess.run([str(binary)],check=True)
