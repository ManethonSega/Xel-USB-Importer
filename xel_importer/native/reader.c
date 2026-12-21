/* Read-only TSK worker for sealed disposable image slices, not live media.
 * API: https://www.sleuthkit.org/sleuthkit/docs/api-docs/4.15.0-develop/fspage.html
 * External bounded reader: https://www.sleuthkit.org/sleuthkit/docs/api-docs/4.12.1/group__imglib.html
 * No path input. A native parser is not assumed to be safe merely because it reads.
 */
#define _GNU_SOURCE
#include <tsk/libtsk.h>
#include <seccomp.h>
#include <sys/prctl.h>
#include <sys/resource.h>
#include <sys/stat.h>
#include <sys/socket.h>
#include <fcntl.h>
#include <unistd.h>
#include <stdint.h>
#include <inttypes.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <errno.h>
#include <signal.h>

#define MAX_ENTRIES 100000
#define MAX_DEPTH 512
#define MAX_READ 1048576
typedef struct { TSK_IMG_INFO base; int fd, broker; uint64_t start, length; } Slice;
static unsigned count;
static unsigned long long number(const char *s) {
    char *end; errno=0;
    if (!*s || *s<'0' || *s>'9') exit(2);
    unsigned long long v=strtoull(s,&end,10);
    if(errno || *end) exit(2);
    return v;
}
static void fail(void) { fputs("Native reader refused or could not read image\n",stderr); exit(2); }
/* Private inherited socket protocol. The parent owns the verified image;
 * only a bounded byte stream, never the source descriptor, reaches TSK.
 * Same-host linux/amd64, two uint64_t fields in native byte order. */
static int full_io(int fd, void *buf, size_t n, int writing) {
    char *p=buf;
    while(n) {
        ssize_t r=writing?write(fd,p,n):read(fd,p,n);
        if(r<0 && errno==EINTR) continue;
        if(r<=0) return -1;
        p+=r; n-=(size_t)r;
    }
    return 0;
}
static ssize_t slice_read(TSK_IMG_INFO *image, TSK_OFF_T offset, char *buf, size_t length) {
    Slice *s=(Slice*)image;
    if(offset<0 || (uint64_t)offset>s->length || length>s->length-(uint64_t)offset) return -1;
    if(!s->broker) return pread(s->fd,buf,length,(off_t)(s->start+(uint64_t)offset));
    size_t done=0;
    while(done<length) {
        size_t n=length-done; if(n>MAX_READ) n=MAX_READ;
        uint64_t request[2]={s->start+(uint64_t)offset+done,n};
        if(full_io(s->fd,request,sizeof(request),1) || full_io(s->fd,buf+done,n,0)) return -1;
        done+=n;
    }
    return (ssize_t)done;
}
static void slice_close(TSK_IMG_INFO *image) { free(image); }
static void slice_stat(TSK_IMG_INFO *image, FILE *out) { (void)image; (void)out; }
static void limit(int resource, rlim_t value) {
    struct rlimit r={value,value}; if(setrlimit(resource,&r)) fail();
}
static void isolate(int source,int broker,int stream) {
    /* Fail closed before parsing; allow only necessary process-local syscalls.
       No open, socket, mount, ioctl, fork, exec or writes to the source FD. */
    limit(RLIMIT_AS,512*1024*1024); limit(RLIMIT_CPU,30); limit(RLIMIT_CORE,0);
    if(prctl(PR_SET_NO_NEW_PRIVS,1,0,0,0)) fail();
    scmp_filter_ctx c=seccomp_init(SCMP_ACT_ERRNO(EPERM)); if(!c) fail();
    int calls[]={SCMP_SYS(brk),SCMP_SYS(mmap),SCMP_SYS(munmap),SCMP_SYS(mremap),
        SCMP_SYS(mprotect),SCMP_SYS(madvise),SCMP_SYS(futex),SCMP_SYS(clock_gettime),
        SCMP_SYS(rt_sigaction),SCMP_SYS(rt_sigprocmask),SCMP_SYS(rt_sigreturn),
        SCMP_SYS(exit),SCMP_SYS(exit_group),SCMP_SYS(getpid),SCMP_SYS(gettid),
        SCMP_SYS(getrandom),SCMP_SYS(fstat),SCMP_SYS(newfstatat),SCMP_SYS(lseek),
        SCMP_SYS(close),SCMP_SYS(sched_yield)};
    for(size_t i=0;i<sizeof(calls)/sizeof(calls[0]);i++)
        if(seccomp_rule_add(c,SCMP_ACT_ALLOW,calls[i],0)) fail();
    if(broker) {
        if(seccomp_rule_add(c,SCMP_ACT_ALLOW,SCMP_SYS(read),1,SCMP_A0(SCMP_CMP_EQ,source)) ||
           seccomp_rule_add(c,SCMP_ACT_ALLOW,SCMP_SYS(write),1,SCMP_A0(SCMP_CMP_EQ,source))) fail();
    } else if(seccomp_rule_add(c,SCMP_ACT_ALLOW,SCMP_SYS(pread64),1,SCMP_A0(SCMP_CMP_EQ,source))) fail();
    if(stream && seccomp_rule_add(c,SCMP_ACT_ALLOW,SCMP_SYS(read),1,SCMP_A0(SCMP_CMP_EQ,0))) fail();
    for(int f=1;f<=2;f++)
        if(seccomp_rule_add(c,SCMP_ACT_ALLOW,SCMP_SYS(write),1,SCMP_A0(SCMP_CMP_EQ,f))) fail();
    if(seccomp_load(c)) fail();
    seccomp_release(c);
}
static const char *kind(TSK_FS_FILE *file) {
    if(!file->meta || !(file->meta->flags & TSK_FS_META_FLAG_ALLOC)) return "unreadable";
    if(file->meta->type==TSK_FS_META_TYPE_REG) return "file";
    if(file->meta->type==TSK_FS_META_TYPE_DIR) return "dir";
    if(file->meta->type==TSK_FS_META_TYPE_LNK) return "link";
    return "special";
}
static void visit(TSK_FS_INFO *fs, TSK_INUM_T inode, unsigned parent, TSK_INUM_T *anc, unsigned depth, int deleted, int deleted_ancestor) {
    if(depth>=MAX_DEPTH) fail();
    for(unsigned i=0;i<depth;i++) if(anc[i]==inode) fail();
    anc[depth]=inode;
    TSK_FS_DIR *dir=tsk_fs_dir_open_meta(fs,inode); if(!dir) fail();
    size_t n=tsk_fs_dir_getsize(dir);
    if(n>MAX_ENTRIES) fail();
    for(size_t i=0;i<n;i++) {
        TSK_FS_FILE *f=tsk_fs_dir_get(dir,i);
        if(!f || !f->name || !f->name->name) fail();
        const char *name=f->name->name;
        if(!strcmp(name,".") || !strcmp(name,"..")
           || f->name->type==TSK_FS_NAME_TYPE_VIRT || f->name->type==TSK_FS_NAME_TYPE_VIRT_DIR || f->name->meta_addr==fs->last_inum || (TSK_FS_TYPE_ISNTFS(fs->ftype) && f->name->meta_addr<16)) {
            tsk_fs_file_close(f); continue; /* deleted, synthetic orphan dir, NTFS system metadata */
        }
        /* FAT deleted paths are candidates only. A deleted directory may
           be visited when both name and metadata remain unallocated. Never
           follow an allocated name/inode beneath a deleted ancestor, or
           interpret reused metadata as a deleted file. Existing bounded
           depth/entry/ancestor checks also apply to these directory walks. */
        int allocated=(f->name->flags & TSK_FS_NAME_FLAG_ALLOC)!=0;
        int unallocated=(!allocated && f->meta && (f->meta->flags & TSK_FS_META_FLAG_UNALLOC)
                         && !(f->meta->flags & TSK_FS_META_FLAG_ALLOC));
        int lost=unallocated && f->meta->type==TSK_FS_META_TYPE_REG;
        int lost_dir=unallocated && f->meta->type==TSK_FS_META_TYPE_DIR;
        if((!deleted && !allocated) ||
           (deleted && !lost && !lost_dir && (deleted_ancestor || !allocated || strcmp(kind(f),"dir")))) {
            tsk_fs_file_close(f);continue;
        }
        size_t len=strnlen(name,4097);
        if(!len || len>4096 || ++count>MAX_ENTRIES) fail();
        unsigned id=count;
        const char *type=lost?"deleted":lost_dir?"dir":kind(f);
        TSK_INUM_T address=f->name->meta_addr;
        if((!strcmp(type,"file") || !strcmp(type,"deleted")) && (f->meta->size<0)) fail();
        uint64_t bytes=(!strcmp(type,"file") || !strcmp(type,"deleted"))?(uint64_t)f->meta->size:0;
        /* Names are hex encoded, so delimiters/newlines cannot forge records. */
        printf("%u\t%u\t%" PRIu64 "\t%s\t%" PRIu64 "\t%" PRId64 "\t%" PRId64 "\t",
             id,parent,(uint64_t)address,type,bytes,f->meta?(int64_t)f->meta->mtime:0,
             f->meta?(int64_t)f->meta->atime:0);
        for(size_t j=0;j<len;j++) printf("%02x",(unsigned char)name[j]);
        putchar('\n');
        tsk_fs_file_close(f);
        if(!strcmp(type,"dir")) visit(fs,address,id,anc,depth+1,deleted,deleted_ancestor || lost_dir);
    }
    tsk_fs_dir_close(dir);
}
int main(int argc, char **argv) {
    if(argc!=6 && argc!=9) fail();
    const char *parent=getenv("XEL_PARENT_PID");
    if(!parent || prctl(PR_SET_PDEATHSIG,SIGKILL,0,0,0) || (uint64_t)getppid()!=number(parent)) fail();
    uint64_t rawfd=number(argv[1]), start=number(argv[2]), length=number(argv[3]), sector=number(argv[4]);
    if(rawfd<3 || rawfd>65535 || (sector!=512 && sector!=4096) || !length || start%sector || length%sector) fail();
    int fd=(int)rawfd;
    struct stat st;
    const char *broker_size=getenv("XEL_BROKER_SIZE");
    int broker=broker_size!=NULL;
    if(fstat(fd,&st)) fail();
    if(broker) {
        struct ucred peer; socklen_t plen=sizeof(peer);
        int type=0; socklen_t tlen=sizeof(type);
        uint64_t size=number(broker_size);
        if(!S_ISSOCK(st.st_mode) || getsockopt(fd,SOL_SOCKET,SO_TYPE,&type,&tlen) || type!=SOCK_STREAM ||
           getsockopt(fd,SOL_SOCKET,SO_PEERCRED,&peer,&plen) || plen!=sizeof(peer) ||
           (uint64_t)peer.pid!=number(parent) || peer.uid!=geteuid() ||
           start>size || length>size-start || size>INT64_MAX) fail();
    } else {
        int seals=fcntl(fd,F_GET_SEALS);
        if(!S_ISREG(st.st_mode) || st.st_size<0 ||
           (fcntl(fd,F_GETFL)&O_ACCMODE)!=O_RDONLY || seals<0 ||
           (seals&(F_SEAL_WRITE|F_SEAL_GROW|F_SEAL_SHRINK|F_SEAL_SEAL))!=(F_SEAL_WRITE|F_SEAL_GROW|F_SEAL_SHRINK|F_SEAL_SEAL) ||
           start>(uint64_t)st.st_size || length>(uint64_t)st.st_size-start) fail();
    }
    Slice *s=calloc(1,sizeof(*s)); if(!s) fail();
    s->base.tag=TSK_IMG_INFO_TAG; s->fd=fd; s->start=start; s->length=length; s->broker=broker;
    int stream=argc==6 && !strcmp(argv[5],"stream");
    isolate(fd,broker,stream);
    if(argc==6 && !strcmp(argv[5],"probe")) {
        if(broker) fail();
        errno=0;
        if(open("/dev/null",O_RDONLY)!=-1 || errno!=EPERM) fail();
        errno=0;
        if(pwrite(fd,"X",1,0)!=-1 || errno!=EPERM) fail();
        puts("XEL restricted parser probe passed");
        return fflush(stdout)?2:0;
    }
    TSK_IMG_INFO *img=tsk_img_open_external(s,(TSK_OFF_T)length,(unsigned)sector,slice_read,slice_close,slice_stat);
    if(!img) fail();
    TSK_FS_INFO *fs=tsk_fs_open_img(img,0,TSK_FS_TYPE_DETECT);
    if(!fs) fail();
    const char *type=fs->ftype==TSK_FS_TYPE_NTFS?"ntfs":fs->ftype==TSK_FS_TYPE_EXFAT?"exfat":
        fs->ftype==TSK_FS_TYPE_FAT32?"fat32":fs->ftype==TSK_FS_TYPE_FAT16?"fat16":
        fs->ftype==TSK_FS_TYPE_EXT4?"ext4":NULL;
    if(!type || fs->block_size==0 || fs->block_count>length/fs->block_size) fail();
    if(fs->ftype==TSK_FS_TYPE_NTFS) {
        TSK_FS_FILE *volume=tsk_fs_file_open_meta(fs,NULL,3);
        if(!volume) fail();
        const TSK_FS_ATTR *attr=tsk_fs_file_attr_get_type(volume,(TSK_FS_ATTR_TYPE_ENUM)0x70,0,0);
        unsigned char info[12];
        if(!attr || tsk_fs_attr_read(attr,0,(char*)info,sizeof(info),TSK_FS_FILE_READ_FLAG_NONE)!=(ssize_t)sizeof(info) || (info[10]&1)) fail();
        tsk_fs_file_close(volume);
    }
    int fat=fs->ftype==TSK_FS_TYPE_FAT16 || fs->ftype==TSK_FS_TYPE_FAT32;
    if(stream) {
        /* One bounded command at a time; no arbitrary paths or deleted entries.
           The supervisor sends the exact listed inode and bounded byte range. */
        for(unsigned request=0;request<128;request++) {
            uint64_t fields[4];
            /* EOF is valid only between complete request frames. */
            ssize_t r;
            do { r=read(0,fields,1); } while(r<0 && errno==EINTR);
            if(!r) break;
            if(r!=1 || full_io(0,(char*)fields+1,sizeof(fields)-1,0)) fail();
            uint64_t addr=fields[1],off=fields[2],len=fields[3];
            if(off>INT64_MAX) fail();
            if(len>MAX_READ || addr<fs->first_inum || addr>fs->last_inum) fail();
            TSK_FS_FILE *f=tsk_fs_file_open_meta(fs,NULL,(TSK_INUM_T)addr);
            if(!f || !f->meta || strcmp(kind(f),"file") || (f->meta->flags & TSK_FS_META_FLAG_UNALLOC) || f->meta->size<0 || off>(uint64_t)f->meta->size) fail();
            if(len>(uint64_t)f->meta->size-off) len=(uint64_t)f->meta->size-off;
            char *buf=malloc((size_t)len+1); if(!buf) fail();
            if(len && tsk_fs_file_read(f,(TSK_OFF_T)off,buf,(size_t)len,TSK_FS_FILE_READ_FLAG_NONE)!=(ssize_t)len) fail();
            tsk_fs_file_close(f);
            uint64_t reply[5]={fields[0],addr,off,fields[3],len};
            if(full_io(1,reply,sizeof(reply),1) || full_io(1,buf,(size_t)len,1)) fail();
            free(buf);
        }
    } else if(argc==6 && (!strcmp(argv[5],"list") || (!strcmp(argv[5],"deleted") && fat))) {
        printf("XEL1\t%s\n",type);
        TSK_INUM_T ancestors[MAX_DEPTH];
        visit(fs,fs->root_inum,0,ancestors,0,!strcmp(argv[5],"deleted"),0);
        printf("END\t%u\n",count);
    } else if(argc==9 && (!strcmp(argv[5],"read") || (fat && !strcmp(argv[5],"read-deleted")))) {
        uint64_t addr=number(argv[6]), off=number(argv[7]), len=number(argv[8]);
        if(len>MAX_READ || addr<fs->first_inum || addr>fs->last_inum) fail();
        TSK_FS_FILE *f=tsk_fs_file_open_meta(fs,NULL,(TSK_INUM_T)addr);
        if(!f || !f->meta || f->meta->size<0 || off>(uint64_t)f->meta->size) fail();
        if(!strcmp(argv[5],"read-deleted")) {
            if(f->meta->type!=TSK_FS_META_TYPE_REG || !(f->meta->flags & TSK_FS_META_FLAG_UNALLOC)
                || (f->meta->flags & TSK_FS_META_FLAG_ALLOC)) fail();
        } else if(strcmp(kind(f),"file")) fail();
        if(len>(uint64_t)f->meta->size-off) len=(uint64_t)f->meta->size-off;
        char *buf=malloc((size_t)len+1); if(!buf) fail();
        if(len && tsk_fs_file_read(f,(TSK_OFF_T)off,buf,(size_t)len,TSK_FS_FILE_READ_FLAG_NONE)!=(ssize_t)len) fail();
        if(fwrite(buf,1,(size_t)len,stdout)!=(size_t)len) fail();
        free(buf); tsk_fs_file_close(f);
    } else fail();
    tsk_fs_close(fs); tsk_img_close(img);
    return fflush(stdout)?2:0;
}
