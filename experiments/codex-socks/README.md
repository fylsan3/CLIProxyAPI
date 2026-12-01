# Offline SOCKS bridge experiment

This is a synthetic prototype, not connected to CPA account dispatch. The accompanying REPORT_CN.md describes the previous verification stage; the subsequent upgrade is recorded in ../../tests/UPGRADE_8110_ACCEPTANCE_CN.md.

All destinations and accounts in this experiment are fictional. The test container has no network. No host account volumes are mounted. The experimental bridge restricts proxy ports, not IP addresses; it is not a production network policy.

Reproduce on a local ARM64 Docker engine with an existing Ubuntu runtime image containing Python:

1. Compile lab.go for Linux ARM64: `CGO_ENABLED=0 GOOS=linux GOARCH=arm64 go build -o lab-arm64 lab.go`.
2. Review the Docker context and image in start_lab.py for your isolated test engine. It uses the local `colima-cpa-local` context and `cpa-management-candidate:runtime-base` image.
3. Run `python3 start_lab.py`, wait for the test container to stop, and copy `/lab/out` from that stopped test container to a private results directory.
4. Remove only that stopped test container. Do not commit generated binaries, certificates, or raw runtime logs.

results.json is the previously measured synthetic result, not a new run on every checkout. The Go bridge keeps TLS end to end; it is not a header modifier or credential store.
