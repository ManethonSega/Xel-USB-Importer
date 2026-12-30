// The TrueNAS App only relays authenticated HTTPS to one guest. No TrueNAS API access.
package main

import (
 "crypto/tls"
 "crypto/x509"
 _ "embed"
 "fmt"
 "log"
 "net"
 "net/http"
 "net/http/httputil"
 "net/url"
 "os"
 "time"
)

//go:embed portal.html
var page []byte

func main(){
 host:=os.Getenv("HOST_IP")
 if ip:=net.ParseIP(host);ip==nil||!ip.IsPrivate()||ip.To4()==nil {log.Fatal("Missing LAN address")}
 ca,err:=os.ReadFile("/keys/server.pem")
 roots:=x509.NewCertPool()
 if err!=nil||!roots.AppendCertsFromPEM(ca){log.Fatal("Invalid Xel certificate")}
 target,_:=url.Parse("https://10.231.79.2:8765")
 transport:=&http.Transport{TLSClientConfig:&tls.Config{RootCAs:roots,ServerName:host,MinVersion:tls.VersionTLS12},
 DialContext:(&net.Dialer{Timeout:4*time.Second}).DialContext,TLSHandshakeTimeout:5*time.Second,IdleConnTimeout:90*time.Second}
 relay:=&httputil.ReverseProxy{Transport:transport,Rewrite:func(p *httputil.ProxyRequest){
    p.SetURL(target);p.Out.Host=p.In.Host
 },ErrorHandler:func(w http.ResponseWriter,r *http.Request,e error){http.Error(w,"Xel is starting. Open /xel/ to see its status.",503)}}
 client:=&http.Client{Transport:transport,Timeout:6*time.Second,CheckRedirect:func(r *http.Request,v []*http.Request)error{return http.ErrUseLastResponse}}
 handler:=http.HandlerFunc(func(w http.ResponseWriter,r *http.Request){
    if r.Host!=host+":8765"{http.Error(w,"Unknown host",421);return}
    switch r.URL.Path {
    case "/xel/","/xel":
        w.Header().Set("Content-Type","text/html; charset=utf-8")
        w.Header().Set("Cache-Control","no-store")
        w.Header().Set("Content-Security-Policy","default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'")
        w.Write(page)
    case "/xel/ready":
        w.Header().Set("Cache-Control","no-store")
        req,_:=http.NewRequestWithContext(r.Context(),"GET",target.String()+"/",nil)
        req.Host=r.Host
        resp,e:=client.Do(req)
        if e!=nil{http.Error(w,"Waiting",503);return}
        defer resp.Body.Close()
        if resp.StatusCode<200||resp.StatusCode>=400{http.Error(w,"Waiting",503);return}
        fmt.Fprint(w,"ready")
    default:
        relay.ServeHTTP(w,r)
    }
 })
 server:=&http.Server{Addr:":8765",Handler:handler,ReadHeaderTimeout:10*time.Second,IdleTimeout:90*time.Second,TLSConfig:&tls.Config{MinVersion:tls.VersionTLS12}}
 log.Fatal(server.ListenAndServeTLS("/keys/server.pem","/keys/server.key"))
}
