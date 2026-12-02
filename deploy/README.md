# Direct server deployment

The GitHub Actions build still runs on the existing `60s-docker` self-hosted runner. The deploy job no longer uses GitHub Pages: it atomically publishes each validated release into `/home/ubuntu/60s-site/releases/<commit>` on the Ubuntu host through a bind mount at `/deploy`.

## One-time server preparation

Run from a clean checkout of this branch on the Ubuntu server:

```bash
cd /home/ubuntu
git clone https://github.com/nodesire7/60s.git 60s-deploy-bootstrap
cd 60s-deploy-bootstrap
git fetch origin deploy/60s-server-native-20261202
git checkout deploy/60s-server-native-20261202
bash deploy/bootstrap-server.sh
```

The script:
- backs up the existing runner Compose file before adding the deployment bind mount;
- uses the runner container's actual UID/GID for the host release directory;
- recreates only the `60s-runner` container and restores its systemd-managed runner process;
- creates a dedicated Nginx vhost only if one does not already exist, using the server's existing certificate paths;
- validates Nginx configuration before reloading it.

## DNS cutover

Before merging this branch, change the Cloudflare DNS origin for `60s.gbtgame.me` to this Ubuntu server's public IP. Keep Cloudflare proxying enabled if desired. Do not point the record at the private SSH-side address.

## Release behavior

- Each release is staged in a temporary directory and then renamed into an immutable commit-specific directory.
- `/deploy/current` is switched atomically, so visitors never see a half-copied release.
- Three recent releases are retained for rollback.
- The existing Cloudflare purge and public SHA256 verification remain in the verify job.
- GitHub Pages upload/deploy actions and Pages permissions are removed.
