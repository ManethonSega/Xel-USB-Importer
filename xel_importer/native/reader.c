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

#define MAX_READ 1048576
typedef struct { TSK_IMG_INFO base; int fd, broker; uint64_t start, length; } Slice;
static uint64_t count;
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
    if(!getenv("XEL_MANAGED_USB")) {
        limit(RLIMIT_AS,512*1024*1024);
        limit(RLIMIT_CPU,30);
    }
    limit(RLIMIT_CORE,0);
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
/* Keep ancestors on the heap inside the confined worker. Retain the
 * directory cursor and cycle check without consuming one C frame per level. */
struct cursor {
    struct cursor *up;
    TSK_FS_DIR *dir;
    TSK_INUM_T inode;
    size_t index, size;
    uint64_t parent;
    int deleted_ancestor;
};
static struct cursor *enter(TSK_FS_INFO *fs, struct cursor *up, TSK_INUM_T inode,
                            uint64_t parent, int deleted_ancestor) {
    for(struct cursor *p=up;p;p=p->up) if(p->inode==inode) fail();
    struct cursor *c=calloc(1,sizeof *c);
    if(!c) fail();
    c->dir=tsk_fs_dir_open_meta(fs,inode);
    if(!c->dir) fail();
    c->up=up; c->inode=inode; c->parent=parent;
    c->size=tsk_fs_dir_getsize(c->dir); c->deleted_ancestor=deleted_ancestor;
    return c;
}
static void visit(TSK_FS_INFO *fs, int deleted, TSK_INUM_T start, int shallow) {
    struct cursor *c=enter(fs,NULL,start,0,0);
    while(c) {
        if(c->index==c->size) {
            struct cursor *up=c->up;
            tsk_fs_dir_close(c->dir);
            free(c);
            c=up;
            continue;
        }
        TSK_FS_DIR *dir=c->dir;
        size_t i=c->index++;
        uint64_t parent=c->parent;
        int deleted_ancestor=c->deleted_ancestor;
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
           interpret reused metadata as a deleted file. Resource and ancestor checks also apply to these directory walks. */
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
        if(!len || len>4096 || ++count>INT64_MAX) fail();
        uint64_t id=count;
        const char *type=lost?"deleted":lost_dir?"dir":kind(f);
        TSK_INUM_T address=f->name->meta_addr;
        if((!strcmp(type,"file") || !strcmp(type,"deleted")) && (f->meta->size<0)) fail();
        uint64_t bytes=(!strcmp(type,"file") || !strcmp(type,"deleted"))?(uint64_t)f->meta->size:0;
        /* Names are hex encoded, so delimiters/newlines cannot forge records. */
        printf("%" PRIu64 "\t%" PRIu64 "\t%" PRIu64 "\t%s\t%" PRIu64 "\t%" PRId64 "\t%" PRId64 "\t",
             id,parent,(uint64_t)address,type,bytes,f->meta?(int64_t)f->meta->mtime:0,
             f->meta?(int64_t)f->meta->atime:0);
        for(size_t j=0;j<len;j++) printf("%02x",(unsigned char)name[j]);
        putchar('\n');
        tsk_fs_file_close(f);
        if(!shallow && !strcmp(type,"dir")) c=enter(fs,c,address,id,deleted_ancestor || lost_dir);
    }
}
/* Saved NTFS deleted metadata: enumerate MFT records, not recovered
 * directory index names. Preserve DATA attribute IDs and independent parent
 * generations. An unallocated parent exactly one sequence later is only a
 * candidate relationship (as in DFTT #7), never an intact-path guarantee.
 * No orphan guesses, reused allocated parent, links, compressed/encrypted
 * streams or arbitrary attribute types. The same seccomp/read slice applies.
 */
#define NTFS_META_LIMIT 1000000
#define NTFS_PATH_DEPTH 64

static int ntfs_deleted_record(TSK_FS_FILE *f) {
    return f && f->meta && (f->meta->flags & TSK_FS_META_FLAG_UNALLOC) &&
           !(f->meta->flags & TSK_FS_META_FLAG_ALLOC) &&
           (f->meta->flags & TSK_FS_META_FLAG_USED) && f->meta->seq!=0;
}
static int ntfs_data(const TSK_FS_ATTR *a) {
    return a && a->type==TSK_FS_ATTR_TYPE_NTFS_DATA && a->id!=0 && a->size>=0 &&
           (a->flags & TSK_FS_ATTR_INUSE) &&
           !(a->flags & (TSK_FS_ATTR_ENC|TSK_FS_ATTR_COMP|TSK_FS_ATTR_SPARSE));
}
static int component_safe(const char *s,size_t bound) {
    size_t n=strnlen(s,bound);
    return n && n<bound && strcmp(s,".") && strcmp(s,"..") && !strchr(s,'/') && !strchr(s,':');
}
static void hex_name(const char *s) {
    for(size_t j=0;s[j];j++)printf("%02x",(unsigned char)s[j]);
}
typedef struct {
    char parts[NTFS_PATH_DEPTH][TSK_FS_META_NAME_LIST_NSIZE];
    TSK_INUM_T ancestors[NTFS_PATH_DEPTH];
    unsigned n;
    int uncertain;
} NtfsPath;
static int ntfs_path(TSK_FS_INFO *fs,TSK_FS_FILE *f,NtfsPath *path) {
    if(!f || !f->meta || path->n>=NTFS_PATH_DEPTH) return 0;
    for(unsigned i=0;i<path->n;i++) if(path->ancestors[i]==f->meta->addr)return 0;
    TSK_FS_META_NAME_LIST *name=f->meta->name2;
    /* Multiple metadata names (hard links/DOS aliases) are ambiguous in
       this bounded candidate; do not silently select one. */
    if(!name || name->next || !component_safe(name->name,sizeof(name->name)) || !name->par_seq ||
       name->par_inode<fs->first_inum || name->par_inode>fs->last_inum ||
       (name->par_inode<16 && name->par_inode!=fs->root_inum)) return 0;
    path->ancestors[path->n]=f->meta->addr;
    strcpy(path->parts[path->n++],name->name);
    TSK_FS_FILE *parent=tsk_fs_file_open_meta(fs,NULL,name->par_inode);
    int ok=0;
    if(parent && parent->meta && parent->meta->type==TSK_FS_META_TYPE_DIR && parent->meta->addr==name->par_inode) {
        uint32_t seq=parent->meta->seq;
        int allocated=(parent->meta->flags & TSK_FS_META_FLAG_ALLOC)!=0;
        int lost=ntfs_deleted_record(parent);
        int exact=seq==name->par_seq;
        int previous=lost && name->par_seq<65535 && seq==name->par_seq+1;
        if((allocated && exact) || (lost && (exact||previous))) {
            if(lost)path->uncertain=1;
            if(name->par_inode==fs->root_inum)ok=allocated && exact;
            else ok=ntfs_path(fs,parent,path);
        }
    }
    if(parent)tsk_fs_file_close(parent);
    return ok;
}
static TSK_WALK_RET_ENUM ntfs_candidate(TSK_FS_FILE *f,void *unused) {
    (void)unused;
    if(!ntfs_deleted_record(f) || f->meta->addr<16 || f->meta->type!=TSK_FS_META_TYPE_REG)return TSK_WALK_CONT;
    NtfsPath path={0};
    if(!ntfs_path(f->fs_info,f,&path))return TSK_WALK_CONT;
    int attrs=tsk_fs_file_attr_getsize(f);
    if(attrs<0 || attrs>1024)fail();
    for(int i=0;i<attrs;i++) {
        const TSK_FS_ATTR *a=tsk_fs_file_attr_get_idx(f,i);
        if(!ntfs_data(a))continue;
        if(a->name && (!a->name_size || a->name_size>4097 || !component_safe(a->name,a->name_size)))continue;
        if(++count>INT64_MAX)fail();
        printf("%" PRIu64 "\t%" PRIu64 "\t%u\t%u\t%" PRIu64 "\t%" PRId64 "\t%" PRId64 "\t%d\t",
               count,(uint64_t)f->meta->addr,f->meta->seq,a->id,(uint64_t)a->size,
               (int64_t)f->meta->mtime,(int64_t)f->meta->atime,path.uncertain);
        for(unsigned j=path.n;j>0;j--) {
            if(j!=path.n)putchar('/');
            hex_name(path.parts[j-1]);
        }
        putchar('\t');if(a->name)hex_name(a->name);putchar('\n');
    }
    return TSK_WALK_CONT;
}
/* Independent NTFS mount-eligibility probe. This is deliberately separate
 * from historical saved-image recovery and ordinary listing. The same
 * bounded seccomp parser sees a sealed fixture or an authorized byte
 * channel, never a kernel block or mount descriptor. A clean marker and
 * hibernation header are not a structural consistency/health guarantee.
 * Reference: libtsk NTFS name comparison; ntfs-3g hibernation semantics.
 */
static void ntfs_mount_eligibility(TSK_FS_INFO *fs) {
    if(fs->ftype!=TSK_FS_TYPE_NTFS || !fs->name_cmp) fail();
    TSK_FS_DIR *root=tsk_fs_dir_open_meta(fs,fs->root_inum);
    if(!root) fail();
    size_t entries=tsk_fs_dir_getsize(root);
    unsigned found=0;
    for(size_t i=0;i<entries;i++) {
        TSK_FS_FILE *file=tsk_fs_dir_get(root,i);
        if(!file || !file->name || !file->name->name) fail();
        const TSK_FS_NAME *name=file->name;
        int allocated=(name->flags & TSK_FS_NAME_FLAG_ALLOC)!=0;
        if(allocated && !fs->name_cmp(fs,name->name,"hiberfil.sys")) {
            if(++found!=1 || !file->meta || !(file->meta->flags & TSK_FS_META_FLAG_ALLOC) ||
               file->meta->flags & TSK_FS_META_FLAG_UNALLOC ||
               file->meta->type!=TSK_FS_META_TYPE_REG || file->meta->seq!=name->meta_seq ||
               file->meta->addr!=name->meta_addr || file->meta->size<4096) fail();
            const TSK_FS_ATTR *attr=NULL;
            int attrs=tsk_fs_file_attr_getsize(file);
            if(attrs<0 || attrs>1024) fail();
            for(int j=0;j<attrs;j++) {
                const TSK_FS_ATTR *candidate=tsk_fs_file_attr_get_idx(file,j);
                if(!candidate) fail();
                if(candidate->type==TSK_FS_ATTR_TYPE_NTFS_DATA && (!candidate->name || !*candidate->name)) {
                    if(attr || !ntfs_data(candidate) || candidate->size<4096) fail();
                    attr=candidate;
                }
            }
            unsigned char header[4096];
            if(!attr || tsk_fs_attr_read(attr,0,(char*)header,sizeof(header),TSK_FS_FILE_READ_FLAG_NONE)!=(ssize_t)sizeof(header)) fail();
            for(size_t j=0;j<sizeof(header);j++) if(header[j]) fail();
        }
        tsk_fs_file_close(file);
    }
    tsk_fs_dir_close(root);
    puts("XELNTFS-MOUNT-CLEAN-MARKER-1");
}
int main(int argc, char **argv) {
    if(argc!=6 && argc!=7 && argc!=9 && argc!=11) fail();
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
    int ext_eof=argc==9 && !strcmp(argv[5],"eof-ext4");
    if(ext_eof && (!broker || number(argv[8])!=1)) fail();
    TSK_FS_INFO *fs=tsk_fs_open_img(img,0,ext_eof?TSK_FS_TYPE_EXT_DETECT:TSK_FS_TYPE_DETECT);
    if(!fs) fail();
    const char *type=fs->ftype==TSK_FS_TYPE_NTFS?"ntfs":fs->ftype==TSK_FS_TYPE_EXFAT?"exfat":
        fs->ftype==TSK_FS_TYPE_FAT32?"fat32":fs->ftype==TSK_FS_TYPE_FAT16?"fat16":fs->ftype==TSK_FS_TYPE_FAT12?"fat12":
        fs->ftype==TSK_FS_TYPE_EXT4?"ext4":fs->ftype==TSK_FS_TYPE_EXT3?"ext3":
        fs->ftype==TSK_FS_TYPE_EXT2?"ext2":fs->ftype==TSK_FS_TYPE_HFS?"hfs+":NULL;
    if(type && fs->ftype==TSK_FS_TYPE_HFS) {
        char sig[2];
        if(tsk_img_read(img,1024,sig,sizeof(sig))!=2 || sig[0]!='H' || (sig[1]!='+' && sig[1]!='X')) fail();
        if(sig[1]=='X') type="hfsx";
    }
    int fat=fs->ftype==TSK_FS_TYPE_FAT16 || fs->ftype==TSK_FS_TYPE_FAT32;
    int deleted_fat=fat || fs->ftype==TSK_FS_TYPE_FAT12;
    int exfat=fs->ftype==TSK_FS_TYPE_EXFAT;
    int metadata=fat && ((argc==6 && !strcmp(argv[5],"deleted")) ||
                          (argc==9 && !strcmp(argv[5],"read-deleted")));
    if(!type || fs->block_size==0) fail();
    uint64_t supplied=length/fs->block_size;
    /* A saved FAT volume may declare exactly one missing tail block (DFTT
       #6). Never offer allocated extraction for this geometry. Only bounded
       deleted metadata candidates may be considered; slice_read still
       refuses every byte beyond the supplied verified image. */
    if(fs->block_count>supplied && (!metadata || length%fs->block_size || fs->block_count-supplied!=1)) fail();
    if(fs->ftype==TSK_FS_TYPE_NTFS) {
        TSK_FS_FILE *volume=tsk_fs_file_open_meta(fs,NULL,3);
        if(!volume) fail();
        const TSK_FS_ATTR *attr=tsk_fs_file_attr_get_type(volume,(TSK_FS_ATTR_TYPE_ENUM)0x70,0,0);
        unsigned char info[12];
        if(!attr || tsk_fs_attr_read(attr,0,(char*)info,sizeof(info),TSK_FS_FILE_READ_FLAG_NONE)!=(ssize_t)sizeof(info) || (info[10]&1)) fail();
        tsk_fs_file_close(volume);
    }
    if(ext_eof) {
        /* No cached size, no payload and no retry on mismatch. */
        uint64_t addr=number(argv[6]), off=number(argv[7]);
        if(fs->ftype!=TSK_FS_TYPE_EXT4 || addr<fs->first_inum || addr>fs->last_inum) fail();
        TSK_FS_FILE *f=tsk_fs_file_open_meta(fs,NULL,(TSK_INUM_T)addr);
        if(!f || !f->meta || f->meta->size<0 || (uint64_t)f->meta->size!=off || strcmp(kind(f),"file")) fail();
        tsk_fs_file_close(f);
    } else if(argc==6 && !strcmp(argv[5],"mount-ntfs-state")) {
        ntfs_mount_eligibility(fs);
    } else if(argc==6 && !strcmp(argv[5],"deleted-ntfs") && fs->ftype==TSK_FS_TYPE_NTFS) {
        if(fs->last_inum<fs->first_inum || (!getenv("XEL_MANAGED_USB") && fs->last_inum-fs->first_inum>=NTFS_META_LIMIT))fail();
        puts("XELNTFS1");
        if(tsk_fs_meta_walk(fs,fs->first_inum,fs->last_inum,
                            TSK_FS_META_FLAG_UNALLOC|TSK_FS_META_FLAG_USED,ntfs_candidate,NULL))fail();
        printf("END\t%" PRIu64 "\n",count);
    } else if(argc==11 && !strcmp(argv[5],"read-deleted-ntfs") && fs->ftype==TSK_FS_TYPE_NTFS) {
        uint64_t addr=number(argv[6]),seq=number(argv[7]),attrid=number(argv[8]),
                 off=number(argv[9]),len=number(argv[10]);
        if(addr<16 || addr<fs->first_inum || addr>fs->last_inum || !seq || seq>UINT32_MAX ||
           !attrid || attrid>UINT16_MAX || len>MAX_READ)fail();
        TSK_FS_FILE *f=tsk_fs_file_open_meta(fs,NULL,(TSK_INUM_T)addr);
        if(!ntfs_deleted_record(f) || f->meta->addr!=addr || f->meta->seq!=seq || f->meta->type!=TSK_FS_META_TYPE_REG)fail();
        const TSK_FS_ATTR *a=tsk_fs_file_attr_get_type(f,TSK_FS_ATTR_TYPE_NTFS_DATA,(uint16_t)attrid,1);
        if(!ntfs_data(a) || a->id!=attrid || off>(uint64_t)a->size || len>(uint64_t)a->size-off)fail();
        char *buf=malloc((size_t)len+1);if(!buf)fail();
        if(len && tsk_fs_attr_read(a,(TSK_OFF_T)off,buf,(size_t)len,TSK_FS_FILE_READ_FLAG_NONE)!=(ssize_t)len)fail();
        if(fwrite(buf,1,(size_t)len,stdout)!=(size_t)len)fail();
        free(buf);tsk_fs_file_close(f);
    } else if(stream) {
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
    } else if(argc==7 && !strcmp(argv[5],"directory")) {
        uint64_t address=!strcmp(argv[6],"root")?fs->root_inum:number(argv[6]);
        if(address<fs->first_inum || address>fs->last_inum) fail();
        printf("XEL1\t%s\n",type);
        visit(fs,0,(TSK_INUM_T)address,1);
        printf("END\t%" PRIu64 "\n",count);
    } else if(argc==6 && (!strcmp(argv[5],"list") || (!strcmp(argv[5],"deleted") && deleted_fat) || (!strcmp(argv[5],"deleted-exfat") && exfat))) {
        printf("XEL1\t%s\n",type);
        visit(fs,strcmp(argv[5],"list")!=0,fs->root_inum,0);
        printf("END\t%" PRIu64 "\n",count);
    } else if(argc==9 && (!strcmp(argv[5],"read") || (deleted_fat && !strcmp(argv[5],"read-deleted")) || (exfat && !strcmp(argv[5],"read-deleted-exfat")))) {
        uint64_t addr=number(argv[6]), off=number(argv[7]), len=number(argv[8]);
        if(len>MAX_READ || addr<fs->first_inum || addr>fs->last_inum) fail();
        TSK_FS_FILE *f=tsk_fs_file_open_meta(fs,NULL,(TSK_INUM_T)addr);
        if(!f || !f->meta || f->meta->size<0 || off>(uint64_t)f->meta->size) fail();
        if(strcmp(argv[5],"read")!=0) {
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
