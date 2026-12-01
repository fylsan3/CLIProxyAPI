// Isolated network prototype, not wired into CPA or any real provider.
package main

import (
 "bufio"
 "bytes"
 "context"
 "crypto/rand"
 "crypto/sha1"
 "encoding/base64"
 "crypto/rsa"
 "crypto/tls"
 "crypto/x509"
 "crypto/x509/pkix"
 "encoding/binary"
 "encoding/json"
 "encoding/pem"
 "fmt"
 "io"
 "math/big"
 "net"
 "net/http"
 "os"
 "strconv"
 "strings"
 "sync"
 "time"
)

func must(e error) { if e != nil { panic(e) } }
func emit(v any) { b,_:=json.Marshal(v); fmt.Println(string(b)) }
func readn(r io.Reader,n int) []byte { b:=make([]byte,n);_,e:=io.ReadFull(r,b);must(e);return b }
func relay(a,b net.Conn) { defer a.Close();defer b.Close();done:=make(chan struct{},2);for _,p:=range [][2]net.Conn{{a,b},{b,a}} {go func(dst,src net.Conn){io.CopyBuffer(struct{io.Writer}{dst},struct{io.Reader}{src},make([]byte,32*1024));if t,ok:=dst.(interface{CloseWrite()error});ok{t.CloseWrite()};done<-struct{}{}}(p[0],p[1])};<-done;<-done }
func safe(f func()) { defer func(){if r:=recover();r!=nil{emit(map[string]any{"error":fmt.Sprint(r)})}}();f() }
func tlsConfig() *tls.Config {
 key,e:=rsa.GenerateKey(rand.Reader,2048);must(e)
 t:=&x509.Certificate{SerialNumber:big.NewInt(1),Subject:pkix.Name{CommonName:"fixture.invalid"},DNSNames:[]string{"fixture.invalid"},NotBefore:time.Now().Add(-time.Hour),NotAfter:time.Now().Add(time.Hour*24),KeyUsage:x509.KeyUsageDigitalSignature|x509.KeyUsageKeyEncipherment,ExtKeyUsage:[]x509.ExtKeyUsage{x509.ExtKeyUsageServerAuth},BasicConstraintsValid:true,IsCA:true}
 der,e:=x509.CreateCertificate(rand.Reader,t,t,&key.PublicKey,key);must(e)
 certpem:=pem.EncodeToMemory(&pem.Block{Type:"CERTIFICATE",Bytes:der});must(os.WriteFile("/lab/out/ca.pem",certpem,0644))
 cert,e:=tls.X509KeyPair(certpem,pem.EncodeToMemory(&pem.Block{Type:"RSA PRIVATE KEY",Bytes:x509.MarshalPKCS1PrivateKey(key)}));must(e)
 return &tls.Config{Certificates:[]tls.Certificate{cert},MinVersion:tls.VersionTLS12}
}
func fixture() {
 cfg:=tlsConfig();mux:=http.NewServeMux()
 mux.HandleFunc("/",func(w http.ResponseWriter,r *http.Request){
  body,_:=io.ReadAll(io.LimitReader(r.Body,2<<20));emit(map[string]any{"request":r.URL.Path,"header":r.Header.Get("X-Test"),"bytes":len(body)})
  if r.URL.Path=="/ws" {c,rw,e:=w.(http.Hijacker).Hijack();if e!=nil{return};defer c.Close();sum:=sha1.Sum([]byte(r.Header.Get("Sec-WebSocket-Key")+"258EAFA5-E914-47DA-95CA-C5AB0DC85B11"));rw.WriteString("HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Accept: "+base64.StdEncoding.EncodeToString(sum[:])+"\r\n\r\n");rw.Flush();h:=readn(rw,2);n:=int(h[1]&127);mask:=readn(rw,4);b:=readn(rw,n);for i:=range b{b[i]^=mask[i%4]};c.Write(append([]byte{0x81,byte(n)},b...));return}
  if r.URL.Path=="/hold" {time.Sleep(5*time.Second)}
  if r.URL.Path=="/stream" {w.Header().Set("Content-Type","text/event-stream");for _,s:=range []string{"data: first\n\n","data: last\n\n"}{io.WriteString(w,s);w.(http.Flusher).Flush();time.Sleep(25*time.Millisecond)};return}
  if r.URL.Path=="/upload" {w.Write(body);return};w.Header().Set("X-Fixture","preserved");io.WriteString(w,"OK")
 })
 l,e:=net.Listen("tcp4","127.0.0.1:18443");must(e);emit(map[string]any{"ready":"fixture"});must(http.Serve(tls.NewListener(l,cfg),mux))
}
func socks(port,id string) {
 l,e:=net.Listen("tcp4","127.0.0.1:"+port);must(e);emit(map[string]any{"ready":id})
 for {c,e:=l.Accept();if e!=nil{return};go safe(func(){defer c.Close();c.SetDeadline(time.Now().Add(90*time.Second));h:=readn(c,2);readn(c,int(h[1]));c.Write([]byte{5,2});a:=readn(c,2);u:=string(readn(c,int(a[1])));p:=readn(c,1);pw:=string(readn(c,int(p[0])));if u!=id||pw!="fake"{c.Write([]byte{1,1});return};c.Write([]byte{1,0});h=readn(c,4);if h[3]!=3{panic("domain required")};host:=string(readn(c,int(readn(c,1)[0])));port:=binary.BigEndian.Uint16(readn(c,2));emit(map[string]any{"proxy":id,"host":host,"port":port,"atyp":h[3],"user":u});if host!="fixture.invalid"||port!=443{c.Write([]byte{5,2,0,1,0,0,0,0,0,0});return};b,e:=net.DialTimeout("tcp4","127.0.0.1:18443",time.Second);must(e);c.Write([]byte{5,0,0,1,127,0,0,1,0,0});c.SetDeadline(time.Time{});relay(c,b)})}
}
func socksDial(ctx context.Context,port,id,host string,p uint16)(net.Conn,error) {
 c,e:=(&net.Dialer{Timeout:time.Second}).DialContext(ctx,"tcp4","127.0.0.1:"+port);if e!=nil{return nil,e};ok:=false;defer func(){if !ok{c.Close()}}();c.SetDeadline(time.Now().Add(2*time.Second))
 c.Write([]byte{5,1,2});h:=make([]byte,2);if _,e=io.ReadFull(c,h);e!=nil{return nil,e};if h[1]!=2{return nil,fmt.Errorf("proxy authentication method")}
 c.Write(append(append([]byte{1,byte(len(id))},[]byte(id)...),4,'f','a','k','e'));if _,e=io.ReadFull(c,h);e!=nil{return nil,e};if h[1]!=0{return nil,fmt.Errorf("proxy authentication failed")}
 q:=append([]byte{5,1,0,3,byte(len(host))},[]byte(host)...);q=append(q,byte(p>>8),byte(p));c.Write(q);ans:=make([]byte,10);if _,e=io.ReadFull(c,ans);e!=nil{return nil,e};if ans[1]!=0{return nil,fmt.Errorf("proxy refused")};c.SetDeadline(time.Time{});ok=true;return c,nil
}
func bridge() {
 for _,item:=range [][3]string{{"A","19081","A"},{"B","19082","B"},{"bad-auth","19081","wrong"}} {
  path:="/lab/out/"+item[0]+".sock";l,e:=net.Listen("unix",path);must(e);must(os.Chmod(path,0600))
  go func(l net.Listener,port,id string){for {c,e:=l.Accept();if e!=nil{return};go safe(func(){defer c.Close();c.SetDeadline(time.Now().Add(2*time.Second));r:=bufio.NewReader(io.LimitReader(c,257));line,e:=r.ReadString('\n');must(e);if len(line)>256||strings.TrimSpace(line)!="fixture.invalid:443"{c.Write([]byte("DENIED\n"));return};ctx,cancel:=context.WithTimeout(context.Background(),2*time.Second);defer cancel();b,e:=socksDial(ctx,port,id,"fixture.invalid",443);if e!=nil{c.Write([]byte("PROXY_FAILED\n"));return};c.Write([]byte("OK\n"));c.SetDeadline(time.Time{});relay(c,b)})}}(l,item[1],item[2])
 };emit(map[string]any{"ready":"bridge"});select{}
}
func dial(ctx context.Context,mode,account,addr string)(net.Conn,error) {
 if mode=="direct" {return (&net.Dialer{}).DialContext(ctx,"tcp4","127.0.0.1:18443")}
 c,e:=(&net.Dialer{}).DialContext(ctx,"unix","/lab/out/"+account+".sock");if e!=nil{return nil,e};c.SetDeadline(time.Now().Add(3*time.Second));fmt.Fprintln(c,addr);r:=bufio.NewReader(c);s,e:=r.ReadString('\n');if e!=nil||s!="OK\n"{c.Close();return nil,fmt.Errorf("bridge refused: %s %v",s,e)};c.SetDeadline(time.Time{});return c,nil
}
func client(mode,account,scenario string) {
 ca,e:=os.ReadFile("/lab/out/ca.pem");must(e);roots:=x509.NewCertPool();roots.AppendCertsFromPEM(ca);tlsCfg:=&tls.Config{RootCAs:roots,ServerName:"fixture.invalid",MinVersion:tls.VersionTLS12}
 tr:=&http.Transport{TLSClientConfig:tlsCfg,DialContext:func(ctx context.Context,n,a string)(net.Conn,error){return dial(ctx,mode,account,a)},MaxIdleConnsPerHost:100};defer tr.CloseIdleConnections();cl:=&http.Client{Transport:tr,Timeout:15*time.Second}
 get:=func(path string,body []byte)error{req,_:=http.NewRequest("POST","https://fixture.invalid"+path,bytes.NewReader(body));req.Header.Set("X-Test","unchanged");res,e:=cl.Do(req);if e!=nil{return e};defer res.Body.Close();b,e:=io.ReadAll(res.Body);if e!=nil{return e};if path=="/upload"&&!bytes.Equal(b,body){return fmt.Errorf("body changed")};if path=="/stream"&&string(b)!="data: first\n\ndata: last\n\n"{return fmt.Errorf("stream changed")};if path=="/"&&(string(b)!="OK"||res.Header.Get("X-Fixture")!="preserved"){return fmt.Errorf("response changed")};return nil}
 if scenario=="probe" {out:=map[string]any{};for _,n:=range []string{"tcp4","tcp6","udp4","udp6"}{addr:="127.0.0.1:18443";if strings.HasSuffix(n,"6"){addr="[::1]:18443"};c,e:=net.DialTimeout(n,addr,time.Second);out[n]=fmt.Sprint(e);if e==nil{c.Close()}};emit(out);return}
 if scenario=="basic" {for _,p:=range []string{"/","/stream","/upload"}{b:=[]byte(nil);if p=="/upload"{b=bytes.Repeat([]byte("x"),1<<20)};e:=get(p,b);emit(map[string]any{"path":p,"ok":e==nil,"error":fmt.Sprint(e)})};return}
 if scenario=="ws" {ctx,cancel:=context.WithTimeout(context.Background(),5*time.Second);defer cancel();c,e:=dial(ctx,mode,account,"fixture.invalid:443");must(e);t:=tls.Client(c,tlsCfg);defer t.Close();must(t.Handshake());fmt.Fprint(t,"GET /ws HTTP/1.1\r\nHost: fixture.invalid\r\nConnection: Upgrade\r\nUpgrade: websocket\r\nSec-WebSocket-Version: 13\r\nSec-WebSocket-Key: ZmFrZS1sYWIta2V5LTEyMw==\r\n\r\n");r:=bufio.NewReader(t);status,e:=r.ReadString('\n');must(e);for {s,e:=r.ReadString('\n');must(e);if s=="\r\n"{break}};t.Write([]byte{0x81,0x82,1,2,3,4,'O'^1,'K'^2});frame:=readn(r,4);emit(map[string]any{"upgrade":strings.Contains(status,"101"),"echo":string(frame[2:])});return}
 if scenario=="denied" {c,e:=dial(context.Background(),mode,account,"not-allowed.invalid:443");if c!=nil{c.Close()};emit(map[string]any{"blocked":e!=nil});return}
 if scenario=="once" {e:=get("/",nil);emit(map[string]any{"ok":e==nil,"error":fmt.Sprint(e)});return}
 n,e:=strconv.Atoi(scenario);must(e);start:=time.Now();var wg sync.WaitGroup;var mu sync.Mutex;fails:=0;for i:=0;i<n;i++{wg.Add(1);go func(){defer wg.Done();e:=get("/hold",nil);if e!=nil{mu.Lock();fails++;mu.Unlock()}}()};wg.Wait();emit(map[string]any{"concurrency":n,"failed":fails,"seconds":time.Since(start).Seconds()})
}
func main(){switch os.Args[1]{case "fixture":fixture();case "socks":socks(os.Args[2],os.Args[3]);case "bridge":bridge();case "client":client(os.Args[2],os.Args[3],os.Args[4])}}
