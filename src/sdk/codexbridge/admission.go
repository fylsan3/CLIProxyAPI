package codexbridge

// Codex requests have a separate bounded admission budget. Claude does not
// acquire this semaphore. The bridge also caps active connections independently.
var tasks = make(chan struct{}, 8)

func AcquireTask() bool {
	select {
	case tasks <- struct{}{}:
		return true
	default:
		return false
	}
}
func ReleaseTask() { <-tasks }
