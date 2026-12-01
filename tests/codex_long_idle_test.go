package executor

import (
	"net/http"
	"net/http/httptest"
	"strings"
	"testing"
	"time"

	"github.com/gorilla/websocket"
)

// Inspect the deadline installed on a real websocket's underlying connection.
// The full-duration silent response is covered by the separate transport lab.
func TestCodexWebsocketSilentTurnAllowsOneHour(t *testing.T) {
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		conn, err := (&websocket.Upgrader{}).Upgrade(w, r, nil)
		if err != nil {
			return
		}
		defer conn.Close()
		_, _, _ = conn.ReadMessage()
	}))
	defer server.Close()
	conn, observed := dialDeadlineObservingWebsocket(t, "ws"+strings.TrimPrefix(server.URL, "http"))
	defer conn.Close()
	drainDeadlines(observed.deadlines)
	before := time.Now()
	extendCodexWebsocketReadDeadline(conn)
	select {
	case deadline := <-observed.deadlines:
		if deadline.Before(before.Add(65*time.Minute)) || deadline.After(time.Now().Add(65*time.Minute)) {
			t.Fatalf("silent turn read allowance = %v; want 65 minutes, including margin beyond one hour", deadline.Sub(before))
		}
	case <-time.After(time.Second):
		t.Fatal("no underlying read deadline installed")
	}
}
