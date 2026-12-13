/*
 * qnxpulse_resmgr.c — QNX Neutrino Resource Manager (/dev/qnxpulse)
 * Collects deterministic loop-jitter samples over native QNX IPC
 * and exposes JSONL ring-buffer snapshots on read(fd).
 */

#include <errno.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

#ifdef __QNXNTO__
#include <sys/dispatch.h>
#include <sys/iofunc.h>
#include <sys/neutrino.h>
#include <sys/resmgr.h>
#endif

#define PULSE_RING_CAPACITY 1024
#define PULSE_MSG_TYPE_SAMPLE 0x101

typedef struct {
    uint64_t seq;
    uint64_t timestamp_ns;
    int64_t jitter_ns;
    uint32_t period_us;
    uint8_t deadline_missed;
    char task_name[24];
} pulse_sample_t;

static pulse_sample_t g_ring[PULSE_RING_CAPACITY];
static size_t g_ring_head = 0;
static size_t g_ring_count = 0;

static void ring_push(const pulse_sample_t *sample) {
    g_ring[g_ring_head] = *sample;
    g_ring_head = (g_ring_head + 1) % PULSE_RING_CAPACITY;
    if (g_ring_count < PULSE_RING_CAPACITY) {
        g_ring_count++;
    }
}

static size_t format_snapshot_jsonl(char *buf, size_t max_len) {
    size_t used = 0;
    size_t start = (g_ring_head + PULSE_RING_CAPACITY - g_ring_count) % PULSE_RING_CAPACITY;
    for (size_t i = 0; i < g_ring_count && used < max_len; i++) {
        const pulse_sample_t *s = &g_ring[(start + i) % PULSE_RING_CAPACITY];
        int n = snprintf(
            buf + used,
            max_len - used,
            "{\"seq\":%llu,\"ts_ns\":%llu,\"jitter_ns\":%lld,\"period_us\":%u,\"missed\":%u,\"task\":\"%s\"}\n",
            (unsigned long long)s->seq,
            (unsigned long long)s->timestamp_ns,
            (long long)s->jitter_ns,
            s->period_us,
            (unsigned)s->deadline_missed,
            s->task_name
        );
        if (n < 0 || (size_t)n >= max_len - used) {
            break;
        }
        used += (size_t)n;
    }
    return used;
}

#ifdef __QNXNTO__
static resmgr_connect_funcs_t connect_funcs;
static resmgr_io_funcs_t io_funcs;
static iofunc_attr_t attr;

static int io_read(resmgr_context_t *ctp, io_read_t *msg, RESMGR_OCB_T *ocb) {
    int status = iofunc_read_verify(ctp, msg, ocb, NULL);
    if (status != EOK) {
        return status;
    }
    if ((msg->i.xtype & _IO_XTYPE_MASK) != _IO_XTYPE_NONE) {
        return ENOSYS;
    }

    char *snapshot = malloc(131072);
    if (!snapshot) {
        return ENOMEM;
    }
    size_t total = format_snapshot_jsonl(snapshot, 131072);

    if (ocb->offset >= (off_t)total) {
        free(snapshot);
        _IO_SET_READ_NBYTES(ctp, 0);
        return _RESMGR_NPARTS(0);
    }

    size_t remaining = total - (size_t)ocb->offset;
    size_t nbytes = msg->i.nbytes < remaining ? msg->i.nbytes : remaining;
    SETIOV(ctp->iov, snapshot + ocb->offset, nbytes);
    _IO_SET_READ_NBYTES(ctp, nbytes);
    ocb->offset += (off_t)nbytes;
    int rc = _RESMGR_NPARTS(1);
    MsgReplyv(ctp->rcvid, ctp->status, ctp->iov, 1);
    free(snapshot);
    return _RESMGR_NOREPLY;
}

static int message_callback(message_context_t *ctp, int code, unsigned flags, void *handle) {
    (void)code;
    (void)flags;
    (void)handle;
    pulse_sample_t sample;
    if (ctp->msg->type == PULSE_MSG_TYPE_SAMPLE && ctp->size >= sizeof(pulse_sample_t)) {
        memcpy(&sample, ctp->msg, sizeof(pulse_sample_t));
        ring_push(&sample);
        MsgReply(ctp->rcvid, EOK, NULL, 0);
    } else {
        MsgError(ctp->rcvid, ENOSYS);
    }
    return 0;
}

int main(void) {
    dispatch_t *dpp = dispatch_create();
    if (!dpp) {
        perror("dispatch_create");
        return EXIT_FAILURE;
    }

    resmgr_attr_t resmgr_attr;
    memset(&resmgr_attr, 0, sizeof(resmgr_attr));
    resmgr_attr.nparts_max = 1;
    resmgr_attr.msg_max_size = 2048;

    iofunc_func_init(_RESMGR_CONNECT_NFUNCS, &connect_funcs, _RESMGR_IO_NFUNCS, &io_funcs);
    io_funcs.read = io_read;
    iofunc_attr_init(&attr, S_IFNAM | 0666, 0, 0);

    int id = resmgr_attach(dpp, &resmgr_attr, "/dev/qnxpulse", _FTYPE_ANY, 0, &connect_funcs, &io_funcs, &attr);
    if (id == -1) {
        perror("resmgr_attach(/dev/qnxpulse)");
        return EXIT_FAILURE;
    }

    message_attr_t msg_attr;
    memset(&msg_attr, 0, sizeof(msg_attr));
    msg_attr.nparts_max = 1;
    msg_attr.msg_max_size = sizeof(pulse_sample_t);
    message_attach(dpp, &msg_attr, PULSE_MSG_TYPE_SAMPLE, PULSE_MSG_TYPE_SAMPLE, message_callback, NULL);

    dispatch_context_t *ctp = dispatch_context_alloc(dpp);
    printf("QNX-Pulse resource manager active on /dev/qnxpulse\n");
    while (1) {
        ctp = dispatch_block(ctp);
        if (ctp) {
            dispatch_handler(ctp);
        }
    }
    return EXIT_SUCCESS;
}
#else
int main(void) {
    pulse_sample_t demo = {1, 1000000ULL, 1420, 1000, 0, "motor_ctrl"};
    ring_push(&demo);
    char out[512];
    format_snapshot_jsonl(out, sizeof(out));
    printf("Host preview (compile with qcc on QNX SDP 8.0 for /dev/qnxpulse):\n%s", out);
    return 0;
}
#endif
