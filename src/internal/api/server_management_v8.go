package api

import (
	"net/http"
	"os"

	"github.com/gin-gonic/gin"
	"github.com/router-for-me/CLIProxyAPI/v8/internal/api/handlers/management"
	"github.com/router-for-me/CLIProxyAPI/v8/internal/api/handlers/managementv8"
	coreauth "github.com/router-for-me/CLIProxyAPI/v8/sdk/cliproxy/auth"
)

// registerManagementV8Routes defines the v8 contract independently of v0.
// Configuration paths mirror the v8 YAML tree; operational routes use its groups.
func (s *Server) registerManagementV8Routes() {
	const prefix = "/v8/management"
	s.engine.GET(prefix+"/oauth/callback", s.managementAvailabilityMiddleware(), s.mgmt.GetOAuthCallbackV8)
	s.engine.POST(prefix+"/oauth/callback", s.managementAvailabilityMiddleware(), s.mgmt.PostOAuthCallbackV8)

	v8 := s.engine.Group(prefix)
	v8.Use(s.managementAvailabilityMiddleware(), s.mgmt.Middleware(), func(c *gin.Context) {
		c.Set(management.ConfigV8ContextKey, true)
	})
	v8.GET("/account-environments/snapshot", s.mgmt.AccountConsole)
	v8.POST("/account-environments/action", s.mgmt.AccountConsole)
	v8.GET("/console-channel", s.mgmt.ConsoleStatus)
	v8.GET("/codex/accounts", s.mgmt.CodexAccounts)
	v8.POST("/codex/oauth", s.mgmt.CodexOAuthStart)
	v8.PATCH("/codex/accounts/status", s.mgmt.CodexAccountChange)
	v8.PATCH("/codex/accounts/binding", s.mgmt.CodexAccountChange)
	v8.GET("/codex/proxies", s.mgmt.CodexProxyAdmin)
	v8.PUT("/codex/proxies", s.mgmt.CodexProxyAdmin)
	v8.DELETE("/codex/proxies", s.mgmt.CodexProxyAdmin)
	v8.POST("/test-projects/:action", s.mgmt.LocalProjectAdmin)
	v8.GET("/local-overview", s.mgmt.LocalOverview)
	v8.POST("/local-fixtures/:owner/:action", s.mgmt.LocalFixtureJob)
	v8.GET("/config", s.mgmt.ConfigV8)
	v8.PUT("/config", s.mgmt.ConfigV8)
	v8.PATCH("/config", s.mgmt.ConfigV8)
	v8.GET("/config.yaml", s.mgmt.ConfigV8)
	v8.PUT("/config.yaml", s.mgmt.ConfigV8)
	for _, method := range []string{http.MethodGet, http.MethodPut, http.MethodPatch, http.MethodDelete} {
		v8.Handle(method, "/config/*path", s.mgmt.ConfigV8)
	}

	v8.GET("/server/server-id", s.mgmt.GetServerID)
	v8.GET("/server/latest-version", s.mgmt.GetLatestVersion)
	v8.POST("/requests/api-call", s.mgmt.APICall)
	v8.POST("/routing/cooldown/reset", s.mgmt.ContainerResetQuota)
	mgmtV8 := s.mgmtV8
	if mgmtV8 == nil {
		var authMgr *coreauth.Manager
		if s.handlers != nil {
			authMgr = s.handlers.AuthManager
		}
		mgmtV8 = managementv8.NewHandler(authMgr)
	}
	v8.DELETE("/routing/session-affinity", func(c *gin.Context) {
		if os.Getenv("CPA_CONTAINER_ROUTING") == "1" {
			s.mgmt.ContainerDeleteSessionAffinity(c)
			return
		}
		mgmtV8.DeleteSessionAffinity(c)
	})
	v8.GET("/routing/model-definitions/:channel", s.mgmt.GetStaticModelDefinitions)
	v8.POST("/routing/model-definitions/refresh", s.mgmt.RefreshModelDefinitions)
	v8.POST("/models/refresh", s.mgmt.RefreshModelDefinitions)

	v8.GET("/observability/logs", s.mgmt.GetLogs)
	v8.DELETE("/observability/logs", s.mgmt.DeleteLogs)
	v8.GET("/observability/logs/errors", s.mgmt.GetRequestErrorLogs)
	v8.GET("/observability/logs/errors/:name", s.mgmt.DownloadRequestErrorLog)
	v8.GET("/observability/logs/requests/:id", s.mgmt.GetRequestLogByID)
	v8.GET("/observability/usage/api-keys", s.mgmt.GetAPIKeyUsage)
	v8.GET("/observability/usage/queue", s.mgmt.GetUsageQueue)
	v8.GET("/observability/requests/in-flight", s.mgmt.ContainerInFlight)

	v8.GET("/credentials", s.mgmt.ContainerCredentials)
	v8.POST("/credentials", s.mgmt.UploadAuthFileV8)
	v8.DELETE("/credentials", s.mgmt.DeleteAuthFileV8)
	v8.GET("/credentials/models", s.mgmt.ContainerCredentialModels)
	v8.GET("/credentials/download", s.mgmt.DownloadAuthFile)
	v8.PATCH("/credentials/status", s.mgmt.ContainerCredentialStatus)
	v8.PATCH("/credentials/fields", s.mgmt.ContainerCredentialFields)
	v8.POST("/credentials/refresh", s.mgmt.RefreshAuthFiles)
	v8.POST("/credentials/verify", s.mgmt.VerifyAuthFileV8)
	v8.POST("/oauth/import", s.mgmt.ImportOAuthV8)
	v8.GET("/oauth/auth-url", s.mgmt.ContainerOAuthStart)
	v8.POST("/oauth/auth-url", s.mgmt.ContainerOAuthStart)
	v8.POST("/oauth/siwc/bind", s.mgmt.StartSIWCBind)
	v8.GET("/oauth/siwc/status", s.mgmt.GetSIWCStatus)
	v8.GET("/credentials/siwc/status", s.mgmt.GetSIWCStatus)
	v8.GET("/oauth/status", s.mgmt.GetAuthStatus)
	v8.DELETE("/oauth/session", s.mgmt.CancelAuthSession)

	v8.GET("/plugins", s.mgmt.ListPlugins)
	v8.DELETE("/plugins/:id", s.mgmt.DeletePlugin)
	v8.GET("/plugins/store", s.mgmt.ListPluginStore)
	v8.POST("/plugins/store/:id/install", s.mgmt.InstallPluginFromStore)
	v8.GET("/plugins/:id/quota", s.mgmt.GetPluginQuota)
	v8.POST("/plugins/:id/quota", s.mgmt.FetchPluginQuota)
	v8.DELETE("/plugins/:id/quota", s.mgmt.ResetPluginQuota)
}
