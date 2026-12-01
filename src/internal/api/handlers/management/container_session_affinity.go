package management

import (
	"net/http"

	"github.com/gin-gonic/gin"
	"github.com/router-for-me/CLIProxyAPI/v8/internal/api/handlers/managementv8"
)

// ContainerDeleteSessionAffinity applies the upstream operation to the manager
// that actually owns container dispatch, without changing in-flight requests.
func (h *Handler) ContainerDeleteSessionAffinity(c *gin.Context) {
	pool := h.isolatedProjectPool()
	if err := pool.registerFixtures(c.Request.Context()); err != nil {
		c.JSON(http.StatusServiceUnavailable, gin.H{"error": "account_controller_unavailable"})
		return
	}
	deleteContainerSessionAffinity(c, pool)
}

func deleteContainerSessionAffinity(c *gin.Context, pool *projectPool) {
	query := c.Request.URL.Query()
	if name := query.Get("name"); name != "" && validProjectSlug(name) {
		query.Set("name", pool.executor.namespace+name)
		request := c.Request.Clone(c.Request.Context())
		request.URL.RawQuery = query.Encode()
		c.Request = request
	}
	managementv8.NewHandler(pool.manager).DeleteSessionAffinity(c)
}
