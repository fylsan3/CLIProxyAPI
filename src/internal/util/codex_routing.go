package util

import (
	"github.com/router-for-me/CLIProxyAPI/v8/sdk/codexbridge"
	"strings"
)

// NativeCodexModel selects only an explicitly registered Codex model or its
// reserved names. Shared aliases remain on the existing container route.
func NativeCodexModel(model string) bool {
	if !codexbridge.Enabled() {
		return false
	}
	providers := GetProviderName(model)
	if len(providers) > 0 {
		return len(providers) == 1 && providers[0] == "codex"
	}
	model = strings.ToLower(model)
	return strings.HasPrefix(model, "gpt-") || strings.HasPrefix(model, "codex-")
}
