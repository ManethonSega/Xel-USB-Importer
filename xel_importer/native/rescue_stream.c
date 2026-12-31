/* Translate the bundled ddrescue's reads of a single, private, seekable
   placeholder into offset reads on Xel's existing read-only channel.
   There is no physical disk or device namespace in the web container. */
#define _GNU_SOURCE
#include <errno.h>
#include <stdint.h>
#include <stdlib.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/syscall.h>
#include <unistd.h>

static int channel, input;

__attribute__((constructor)) static void init(void) {
    const char *c=getenv("XEL_RESCUE_CHANNEL"), *i=getenv("XEL_RESCUE_INPUT");
    if (!c || !i) _exit(125);
    channel=atoi(c); input=atoi(i);
    if (channel<3 || input<3) _exit(125);
}

ssize_t read(int fd, void *buf, size_t count) {
    struct stat a,b;
    if (fstat(input,&a)) _exit(125);
    if (fstat(fd,&b) || a.st_dev!=b.st_dev || a.st_ino!=b.st_ino)
        return syscall(SYS_read,fd,buf,count);
    off_t pos=lseek(fd,0,SEEK_CUR);
    if (pos<0 || count>1048576) _exit(125);
    if (pos>=a.st_size || !count) return 0;
    if (count>(size_t)(a.st_size-pos)) count=a.st_size-pos;
    uint64_t q[]={pos,count};
    unsigned char ok;
    if (send(channel,q,sizeof q,MSG_NOSIGNAL)!=sizeof q ||
        recv(channel,&ok,1,MSG_WAITALL)!=1) _exit(125);
    if (!ok) { errno=EIO; return -1; }
    if (recv(channel,buf,count,MSG_WAITALL)!=(ssize_t)count ||
        lseek(fd,count,SEEK_CUR)!=pos+(off_t)count) _exit(125);
    return count;
}
