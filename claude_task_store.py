"""Private, crash-consistent JSON records. No credentials or automatic job replay."""
import contextlib,fcntl,json,os,sqlite3,stat,threading
from pathlib import Path

class Store:
    def __init__(self,path):
        self.path=Path(path);self.lock=threading.RLock();self.closed=False;self.fd=None
        self.path.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
        info=self.path.parent.lstat()
        if not stat.S_ISDIR(info.st_mode) or info.st_uid!=os.getuid() or info.st_mode&0o077:raise ValueError('task_directory_unsafe')
        lock_path=str(self.path)+'.lock'
        self.fd=os.open(lock_path,os.O_CREAT|os.O_RDWR|os.O_NOFOLLOW,0o600)
        try:
            self.check(os.fstat(self.fd));fcntl.flock(self.fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
            fd=os.open(self.path,os.O_CREAT|os.O_RDWR|os.O_NOFOLLOW,0o600)
            try:self.check(os.fstat(fd))
            finally:os.close(fd)
            with self.connect() as db:
                if db.execute('PRAGMA user_version').fetchone()[0] not in (0,1):raise ValueError('task_schema_unsupported')
                if db.execute('PRAGMA quick_check').fetchone()[0]!='ok':raise ValueError('task_database_corrupt')
                db.execute('CREATE TABLE IF NOT EXISTS records(id TEXT PRIMARY KEY,value TEXT NOT NULL)')
                db.execute('PRAGMA user_version=1')
        except BaseException:
            os.close(self.fd);self.fd=None;raise
    @staticmethod
    def check(info):
        if not stat.S_ISREG(info.st_mode) or info.st_uid!=os.getuid() or info.st_nlink!=1 or info.st_mode&0o077:raise ValueError('task_file_unsafe')
    @contextlib.contextmanager
    def connect(self):
        with self.lock:
            if self.closed:raise ValueError('task_store_closed')
            self.check(self.path.lstat())
            for suffix in ('-journal','-wal','-shm'):
                p=Path(str(self.path)+suffix)
                if p.exists() or p.is_symlink():self.check(p.lstat())
            db=sqlite3.connect(self.path,timeout=5)
            try:
                db.execute('PRAGMA journal_mode=DELETE');db.execute('PRAGMA synchronous=FULL')
                with db:yield db
            finally:db.close()
    def all(self):
        with self.connect() as db:return [json.loads(r[0]) for r in db.execute('SELECT value FROM records ORDER BY rowid')]
    def get(self,ident):
        with self.connect() as db:row=db.execute('SELECT value FROM records WHERE id=?',(ident,)).fetchone()
        return json.loads(row[0]) if row else None
    def save(self,ident,value):
        raw=json.dumps(value,ensure_ascii=False,allow_nan=False)
        with self.connect() as db:db.execute('INSERT INTO records VALUES(?,?) ON CONFLICT(id) DO UPDATE SET value=excluded.value',(ident,raw))
    def delete(self,ident):
        with self.connect() as db:db.execute('DELETE FROM records WHERE id=?',(ident,))
    def close(self):
        with self.lock:
            if self.closed:return
            self.closed=True
            if self.fd is not None:os.close(self.fd);self.fd=None
