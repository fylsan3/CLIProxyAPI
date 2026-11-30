package main

import (
 "bytes"
 "encoding/json"
 "io"
 "net/http"
 "net/http/httptest"
 "os"
 "os/exec"
 "path/filepath"
 "strings"
 "sync"
 "sync/atomic"
 "syscall"
 "testing"
 "time"
)

func armCount(t *testing.T, root string, limit int) {
 t.Helper()
 err:=durableWrite(filepath.Join(root,"capture-window.json"),mustArchiveJSON(captureWindow{Mode:"count",Enabled:true,Limit:limit,Session:strings.Repeat("a",24)}))
 if err!=nil {t.Fatal(err)}
}
func TestCountParallelAdmission(t *testing.T){
 root:=t.TempDir();armCount(t,root,3)
 var wg sync.WaitGroup;var got atomic.Int64
 for i:=0;i<100;i++ {wg.Add(1);go func(){defer wg.Done();a,e:=claimCaptureArchive(root,nil);if e!=nil {t.Error(e)};if a!=nil {got.Add(1)}}()};wg.Wait()
 c,e:=readCaptureWindow(root);if e!=nil||got.Load()!=3||c.Claimed!=3||c.Enabled||c.StopReason!="count_reached" {t.Fatal(c,got.Load(),e)}
 dirs,e:=os.ReadDir(filepath.Join(root,"http-samples"));if e!=nil||len(dirs)!=3 {t.Fatal("archive count",len(dirs),e)}
}
func TestCountProcessHelper(t *testing.T){
 if os.Getenv("CPA_COUNT_HELPER")!="1" {return}
 a,e:=claimCaptureArchive(os.Getenv("CPA_COUNT_ROOT"),nil);if e!=nil {t.Fatal(e)}
 if (a!=nil)!=(os.Getenv("CPA_COUNT_EXPECT")=="1") {t.Fatal("unexpected admission")}
}
func TestCountProcessRestartKeepsBudget(t *testing.T){
 root:=t.TempDir();armCount(t,root,2)
 for _,expected:=range []string{"1","1","0"} {
  cmd:=exec.Command(os.Args[0],"-test.run=^TestCountProcessHelper$");cmd.Env=append(os.Environ(),"CPA_COUNT_HELPER=1","CPA_COUNT_ROOT="+root,"CPA_COUNT_EXPECT="+expected)
  if out,e:=cmd.CombinedOutput();e!=nil {t.Fatal(e,string(out))}
 }
 c,e:=readCaptureWindow(root);if e!=nil||c.Claimed!=2||c.active(){t.Fatal(c,e)}
}
func TestCountManualStopUsesSharedFileLock(t *testing.T){
 root:=t.TempDir();armCount(t,root,10)
 lock,e:=os.OpenFile(filepath.Join(root,"capture-window.lock"),os.O_CREATE|os.O_RDWR,0600);if e!=nil{t.Fatal(e)};defer lock.Close()
 if e=syscall.Flock(int(lock.Fd()),syscall.LOCK_EX);e!=nil{t.Fatal(e)}
 started:=make(chan struct{});done:=make(chan *httpArchive,1)
 go func(){close(started);a,e:=claimCaptureArchive(root,nil);if e!=nil{t.Error(e)};done<-a}();<-started
 select {case <-done:t.Fatal("admission ignored management lock");case <-time.After(30*time.Millisecond):}
 c,_:=readCaptureWindow(root);c.Enabled=false;c.StopReason="manual"
 if e=durableWrite(filepath.Join(root,"capture-window.json"),mustArchiveJSON(c));e!=nil {t.Fatal(e)}
 syscall.Flock(int(lock.Fd()),syscall.LOCK_UN)
 select {case a:=<-done:if a!=nil{t.Fatal("admitted after stop")};case <-time.After(time.Second):t.Fatal("stuck")}
}
func TestCountSingleOperationKeepsRetriesAndWholeReply(t *testing.T){
 root:=t.TempDir();armCount(t,root,1)
 a,e:=claimCaptureArchive(root,nil);if e!=nil||a==nil{t.Fatal(e)}
 if captureWindowActive(root){t.Fatal("last admission did not close window")}
 payload:=bytes.Repeat([]byte("response-part\n"),90000)
 srv:=httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter,r *http.Request){b,_:=io.ReadAll(r.Body);if string(b)!="unchanged request"{t.Error("request changed")};w.Write(payload)}));defer srv.Close()
 for i:=0;i<3;i++ {
  req,_:=http.NewRequest("POST",srv.URL+"/v1/messages",strings.NewReader("unchanged request"))
  res,e:=a.send(req,http.DefaultTransport.RoundTrip)
  if e!=nil{t.Fatal(e)};got,e:=io.ReadAll(res.Body);res.Body.Close();if e!=nil||!bytes.Equal(got,payload){t.Fatal("response changed",e)}
 }
 c,_:=readCaptureWindow(root);if c.Claimed!=1||a.status()["state"]!="complete" {t.Fatal(c,a.status())}
 entries,_:=os.ReadDir(a.dir);exchanges:=0;for _,e:=range entries{if e.IsDir(){exchanges++}};if exchanges!=3{t.Fatal(exchanges)}
 another,e:=claimCaptureArchive(root,nil);if e!=nil||another!=nil{t.Fatal("post-limit admission",e)}
}
func TestCountExistingUsageArchiveOneGroup(t *testing.T){
 root:=t.TempDir();armCount(t,root,2)
 a,e:=newHTTPArchive(root,"account-update");if e!=nil{t.Fatal(e)}
 selected,e:=claimCaptureArchive(root,a);if e!=nil||selected!=a{t.Fatal(e)}
 c,_:=readCaptureWindow(root);if c.Claimed!=1{t.Fatal(c)}
 b,e:=os.ReadFile(filepath.Join(a.dir,"capture-session.json"));if e!=nil{t.Fatal(e)};var record map[string]any;if json.Unmarshal(b,&record)!=nil||record["ordinal"]!=float64(1){t.Fatal(string(b))}
}
func TestCountDisabledAndLegacy(t *testing.T){
 root:=t.TempDir();a,e:=claimCaptureArchive(root,nil);if e!=nil||a!=nil{t.Fatal("opt in required",e)}
 if e=durableWrite(filepath.Join(root,"capture-window.json"),[]byte(`{"enabled":true,"expires":4102444800}`));e!=nil{t.Fatal(e)}
 a,e=claimCaptureArchive(root,nil);if e!=nil||a==nil{t.Fatal("legacy window broken",e)}
 c,_:=readCaptureWindow(root);if c.Mode!=""||c.Claimed!=0{t.Fatal(c)}
}
