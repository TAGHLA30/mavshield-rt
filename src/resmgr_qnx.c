/*
 * QNX resource manager: a read-only file, /dev/mavshield, with the gateway's
 * status. It runs in its own thread, so a slow reader never delays messages.
 */
#ifdef __QNX__
/* tell the headers which types our handlers receive */
struct _iofunc_ocb;
#define RESMGR_OCB_T struct _iofunc_ocb
#define IOFUNC_ATTR_T struct _iofunc_attr

#include <errno.h>
#include <pthread.h>
#include <secpol/secpol.h>
#include <stdio.h>
#include <string.h>
#include <sys/dispatch.h>
#include <sys/iofunc.h>
#include <sys/neutrino.h>
#include <sys/stat.h>
#include <time.h>

#include "eventlog.h"
#include "status.h"

#define DEVICE "/dev/mavshield"

static resmgr_connect_funcs_t connect_funcs;
static resmgr_io_funcs_t io_funcs;
static iofunc_attr_t attr;
static dispatch_t *dpp;

static int io_read(resmgr_context_t *ctp, io_read_t *msg, iofunc_ocb_t *ocb)
{
    /* one reply buffer is enough: this resource manager has one thread */
    static char text[2048];
    static size_t length;

    int rc = iofunc_read_verify(ctp, msg, ocb, NULL);
    if (rc != EOK)
        return rc;
    if ((msg->i.xtype & _IO_XTYPE_MASK) != _IO_XTYPE_NONE)
        return ENOSYS;

    if (ocb->offset == 0 || length == 0) {  /* a new read: new snapshot */
        struct timespec ts;
        clock_gettime(CLOCK_MONOTONIC, &ts);
        length = status_format(text, sizeof text,
                               (int64_t)ts.tv_sec * 1000 + ts.tv_nsec / 1000000);
    }

    size_t offset = (size_t)ocb->offset;
    size_t n = offset < length ? length - offset : 0;
    if (n > msg->i.nbytes)
        n = msg->i.nbytes;
    MsgReply(ctp->rcvid, n, text + offset, n);
    ocb->offset += n;
    return _RESMGR_NOREPLY;
}

/* File modes do not stop root, so refuse opening for writing ourselves. */
static int io_open(resmgr_context_t *ctp, io_open_t *msg, RESMGR_HANDLE_T *handle,
                   void *extra)
{
    if (msg->connect.ioflag & _IO_FLAG_WR)
        return EROFS;
    return iofunc_open_default(ctp, msg, handle, extra);
}

static void *serve(void *arg)
{
    dispatch_context_t *ctp = dispatch_context_alloc(dpp);
    (void)arg;
    while (ctp) {
        dispatch_context_t *next = dispatch_block(ctp);
        if (next) {
            ctp = next;
            dispatch_handler(ctp);
        }
    }
    return NULL;
}

int status_resmgr_start(int priority)
{
    dpp = dispatch_create();
    if (!dpp) {
        perror("dispatch_create");
        return -1;
    }
    iofunc_func_init(_RESMGR_CONNECT_NFUNCS, &connect_funcs, _RESMGR_IO_NFUNCS,
                     &io_funcs);
    io_funcs.read = io_read;
    connect_funcs.open = io_open;
    iofunc_attr_init(&attr, S_IFNAM | 0444, NULL, NULL);  /* read only */

    resmgr_attr_t resmgr_attr;
    memset(&resmgr_attr, 0, sizeof resmgr_attr);
    resmgr_attr.nparts_max = 1;
    resmgr_attr.msg_max_size = 2048;

    /* Like resmgr_attach(), but a system security policy may set the
     * permissions of the path. */
    bool policy_used = false;
    const char *how = "secpol_resmgr_attach";
    int id = secpol_resmgr_attach(NULL, dpp, &resmgr_attr, DEVICE, _FTYPE_ANY, 0,
                                  &connect_funcs, &io_funcs, &attr, &policy_used);
    if (id == -1) {
        how = "resmgr_attach";
        id = resmgr_attach(dpp, &resmgr_attr, DEVICE, _FTYPE_ANY, 0,
                           &connect_funcs, &io_funcs, &attr);
    }
    if (id == -1) {
        perror("attach " DEVICE);
        return -1;
    }
    printf("[status] %s created with %s (policy permissions: %s)\n", DEVICE, how,
           policy_used ? "yes" : "no");
    eventlog_write(EVENT_INFO, "%s created with %s", DEVICE, how);

    pthread_attr_t thread_attr;
    pthread_attr_init(&thread_attr);
    pthread_attr_setdetachstate(&thread_attr, PTHREAD_CREATE_DETACHED);
    pthread_attr_setinheritsched(&thread_attr, PTHREAD_EXPLICIT_SCHED);
    struct sched_param param;
    memset(&param, 0, sizeof param);
    param.sched_priority = priority;
    pthread_attr_setschedpolicy(&thread_attr, SCHED_RR);
    pthread_attr_setschedparam(&thread_attr, &param);

    pthread_t thread;
    int err = pthread_create(&thread, &thread_attr, serve, NULL);
    pthread_attr_destroy(&thread_attr);
    if (err != 0) {
        fprintf(stderr, "status thread: %s\n", strerror(err));
        return -1;
    }
    pthread_setname_np(thread, "status");
    return 0;
}
#else
typedef int resmgr_qnx_unused;  /* nothing to build on other systems */
#endif
