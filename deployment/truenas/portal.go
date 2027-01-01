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
	"net/netip"
	"net/url"
	"os"
	"strings"
	"time"
)

//go:embed portal.html
var page []byte

// Follow one adapter. Losing the lease or finding a different interface closes
// the socket. Never fall back to a wildcard, a public address or a second NIC.
func activeAddress(name, mac string) (string, string) {
	nic, err := net.InterfaceByName(name)
	if err != nil || nic.Flags&net.FlagUp == 0 {
		return "", "network adapter unavailable or down"
	}
	if mac == "" || nic.HardwareAddr.String() != mac {
		return "", "adapter identity mismatch"
	}
	addresses, err := nic.Addrs()
	if err != nil {
		return "", "cannot read adapter addresses"
	}
	found := ""
	for _, addr := range addresses {
		subnet, err := netip.ParsePrefix(addr.String())
		if err != nil {
			continue
		}
		ip := subnet.Addr()
		if !ip.Is4() || !ip.IsPrivate() {
			continue
		}
		if subnet.Overlaps(netip.MustParsePrefix("10.231.79.0/30")) {
			return "", "private reader network overlaps the adapter"
		}
		if found != "" && found != ip.String() {
			return "", "multiple private IPv4 addresses"
		}
		found = ip.String()
	}
	if found == "" {
		return "", "waiting for private IPv4 address"
	}
	return found, ""
}

func watch(name, mac string, handler func(string) http.Handler) {
	var server *http.Server
	var bound, lastReason string
	var done chan error
	for {
		ip, reason := activeAddress(name, mac)
		if reason != lastReason {
			if reason != "" {
				log.Print("Xel portal waiting: ", reason)
			}
			lastReason = reason
		}
		if ip != bound && server != nil {
			server.Close()
			<-done
			server = nil
			bound = ""
		}
		if ip != "" && server == nil {
			listener, err := net.Listen("tcp4", net.JoinHostPort(ip, "8765"))
			if err != nil {
				log.Print("Waiting for the local Xel port")
				time.Sleep(3 * time.Second)
				continue
			}
			bound = ip
			server = newServer(handler(ip))
			done = make(chan error, 1)
			go func(s *http.Server) {
				done <- s.ServeTLS(listener, "/keys/server.pem", "/keys/server.key")
			}(server)
			log.Print("Xel is listening on the private network adapter")
		}
		select {
		case err := <-done:
			log.Fatal(err)
		case <-time.After(2 * time.Second):
		}
	}
}

func newServer(h http.Handler) *http.Server {
	return &http.Server{Addr: ":8765", Handler: h, ReadHeaderTimeout: 10 * time.Second, IdleTimeout: 90 * time.Second,
		TLSConfig: &tls.Config{MinVersion: tls.VersionTLS12}}
}

func main() {
	host := os.Getenv("HOST_IP")
	if ip := net.ParseIP(host); ip == nil || !ip.IsPrivate() || ip.To4() == nil {
		log.Fatal("Missing LAN address")
	}
	ca, err := os.ReadFile("/keys/server.pem")
	roots := x509.NewCertPool()
	if err != nil || !roots.AppendCertsFromPEM(ca) {
		log.Fatal("Invalid Xel certificate")
	}
	target, _ := url.Parse("https://10.231.79.2:8765")
	if os.Getenv("XEL_METHOD") == "D+" {
		target, _ = url.Parse("https://127.0.0.1:18765")
	}
	transport := &http.Transport{TLSClientConfig: &tls.Config{RootCAs: roots, ServerName: host, MinVersion: tls.VersionTLS12},
		DialContext: (&net.Dialer{Timeout: 4 * time.Second}).DialContext, TLSHandshakeTimeout: 5 * time.Second, IdleConnTimeout: 90 * time.Second}
	connectionPage := func(w http.ResponseWriter, status int) {
    w.Header().Set("Content-Type","text/html; charset=utf-8")
    w.Header().Set("Cache-Control","no-store")
    w.Header().Set("Content-Security-Policy","default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'")
    w.WriteHeader(status)
    title := "C / Dedicated USB card"
    if os.Getenv("XEL_METHOD")=="D+" {title="D+ / Standard USB ports"}
    if os.Getenv("XEL_COMBINED")=="1" {title="Combined / Card + Standard USB"}
    fmt.Fprint(w,strings.Replace(string(page),"OPTION C &nbsp; / &nbsp; SERVER", title,1))
 }
 relay := &httputil.ReverseProxy{Transport: transport, Rewrite: func(p *httputil.ProxyRequest) {
		// Guest identity and its trusted certificate stay private and stable.
		p.SetURL(target)
		p.Out.Host = host + ":8765"
		p.Out.Header.Del("Authorization")
		p.Out.Header.Del("Cookie")
		if session, err := p.In.Cookie("xel_session"); err == nil {
			p.Out.AddCookie(session)
		}
		if p.In.Header.Get("Origin") != "" {
			p.Out.Header.Set("Origin", "https://"+p.Out.Host)
		}
	}, ModifyResponse: func(resp *http.Response) error {
		cookies := resp.Cookies()
		resp.Header.Del("Set-Cookie")
		for _, cookie := range cookies {
			if cookie.Name == "xel_session" && cookie.Domain == "" {
				resp.Header.Add("Set-Cookie", cookie.String())
			}
		}
		return nil
	}, ErrorHandler: func(w http.ResponseWriter, r *http.Request, e error) {
		w.Header().Set("Cache-Control", "no-store")
        if r.Method=="GET" && (r.URL.Path=="/archive" || r.URL.Path=="/") {
            connectionPage(w,503)
            return
        }
        w.Header().Set("Content-Type","application/json")
        w.WriteHeader(503)
        fmt.Fprint(w,`{"detail":"The portal lost contact with Xel. Check transfer status after reconnecting before repeating any action."}`)
	}}
	client := &http.Client{Transport: transport, Timeout: 6 * time.Second, CheckRedirect: func(r *http.Request, v []*http.Request) error { return http.ErrUseLastResponse }}
	dns := os.Getenv("LAN_DNS")
	handler := func(ip string) http.Handler {
		return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
			authority := strings.ToLower(r.Host)
			if authority != ip+":8765" && (dns == "" || authority != dns+":8765") {
				http.Error(w, "Unknown host", 421)
				return
			}
			origins := r.Header.Values("Origin")
			if len(origins) > 1 || (len(origins) == 1 && origins[0] != "https://"+authority) ||
				(len(origins) == 0 && r.Method != "GET" && r.Method != "HEAD") {
				http.Error(w, "Use the local Xel page", 403)
				return
			}
			switch r.URL.Path {
			case "/xel/", "/xel":
				connectionPage(w,200)
            case "/xel/ready":
				w.Header().Set("Cache-Control", "no-store")
				req, _ := http.NewRequestWithContext(r.Context(), "GET", target.String()+"/", nil)
				req.Host = host + ":8765"
				resp, e := client.Do(req)
				if e != nil {
					http.Error(w, "The portal could not connect to Xel.", 503)
					return
				}
				defer resp.Body.Close()
				if resp.StatusCode < 200 || resp.StatusCode >= 400 {
					http.Error(w, fmt.Sprintf("Xel replied with HTTP %d.",resp.StatusCode), 503)
					return
				}
				fmt.Fprint(w, "ready")
			default:
				relay.ServeHTTP(w, r)
			}
		})
	}
	if name := os.Getenv("LAN_INTERFACE"); name != "" {
		watch(name, os.Getenv("LAN_MAC"), handler)
		return
	}
	// Previous fixed-address App configurations publish one explicit Docker port.
	log.Fatal(newServer(handler(host)).ListenAndServeTLS("/keys/server.pem", "/keys/server.key"))
}
