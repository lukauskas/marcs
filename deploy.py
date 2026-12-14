#!/usr/bin/env python
import click
import tempfile
import shutil
import os
import yaml

from sh import docker, ssh, gzip, scp, docker_compose, Command, ErrorReturnCode_1
import tarfile
import hashlib

here = os.path.dirname(os.path.abspath(__file__))

build_images = Command("./prebuild_prod.sh")

# Where on the server copies of the deployed marcs.for-web archives are kept
REMOTE_BACKUP_DIR = 'backups/marcs-for-web'


def sha256_of_file(path, chunk_size=1 << 20):
    digest = hashlib.sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(chunk_size), b''):
            digest.update(chunk)
    return digest.hexdigest()


def remote_sha256(server_key, server_uri, remote_path):
    output = str(ssh('-i', server_key, server_uri, f'sha256sum {remote_path}'))
    return output.split()[0]


def backup_archive(marcs_for_web_archive, server_key, server_uri):
    """Uploads the marcs.for-web archive the images are built from to the server,
    and checks that the copy there has the same SHA-256 as the local file.

    Each archive goes to its own folder, named after its hash, so an archive
    that was deployed before is not uploaded again, and none is overwritten.
    """
    local_hash = sha256_of_file(marcs_for_web_archive)
    print(f'marcs.for-web archive: {marcs_for_web_archive}')
    print(f'  sha256 (local):  {local_hash}')

    remote_dir = f'{REMOTE_BACKUP_DIR}/{local_hash}'
    remote_path = f'{remote_dir}/{os.path.basename(marcs_for_web_archive)}'

    try:
        ssh('-i', server_key, server_uri, f'test -f {remote_path}')
        already_there = True
    except ErrorReturnCode_1:
        already_there = False

    if already_there:
        print(f'  already on the server at {remote_path}')
    else:
        print(f'  uploading to {server_uri}:{remote_path}')
        ssh('-i', server_key, server_uri, f'mkdir -p {remote_dir}')
        # Upload under a temporary name and rename it only once it is complete
        scp('-i', server_key, marcs_for_web_archive, f'{server_uri}:{remote_path}.partial')
        ssh('-i', server_key, server_uri, f'mv {remote_path}.partial {remote_path}')

    server_hash = remote_sha256(server_key, server_uri, remote_path)
    print(f'  sha256 (server): {server_hash}')
    if server_hash != local_hash:
        raise RuntimeError(f'The copy of the archive on the server ({remote_path}) '
                           f'does not match the local file: {server_hash} != {local_hash}')

    ssh('-i', server_key, server_uri,
        f"echo '{local_hash}  {os.path.basename(remote_path)}' > {remote_dir}/SHA256SUMS")
    return local_hash, remote_path


def create_images(marcs_for_web_archive, server_key, server_uri):
    print('Building prod images')
    # build_images(marcs_for_web_archive)

    with open(os.path.join(here, 'docker-compose.prod.yml')) as f:
        compose = yaml.safe_load(f)
        services = compose['services']

    images = [service['image'] for service in services.values()]

    # Back up the data before anything on the server is touched
    print('Backing up the marcs.for-web archive on the server')
    archive_hash, archive_remote_path = backup_archive(marcs_for_web_archive, server_key, server_uri)

    print('Stopping server')
    ssh('-i', server_key, server_uri, 'docker compose -f docker-compose.yml -f docker-compose.prod.onserver.yml down')

    print('Cleaning up')
    try:
        ssh('-i', server_key, server_uri, 'docker rmi $(docker images -a -q)')
    except ErrorReturnCode_1:
        print("Cleanup failed, probably because no images were found. Ignoring this error.")

    print('Saving images and transferring to {}'.format(server_uri))

    # Save images locally and pipe them through ssh
    ssh(docker('save', *images, _piped=True),
        '-C', '-i', server_key, server_uri, 'docker load')
    print('Starting the server again')
    ssh('-i', server_key, server_uri, 'docker compose -f docker-compose.yml -f docker-compose.prod.onserver.yml up -d')
    print('Done')
    print(f'Deployed from marcs.for-web archive with sha256 {archive_hash}')
    print(f'A copy of it is on {server_uri} at ~/{archive_remote_path}')

    print(f"Note that you might want to reset cache on {server_uri}. To do this, SSH to the server and `rm -rf cache/proxy/*`. You will need sudo access for that.")


@click.command()
@click.argument('marcs_for_web_archive')
@click.argument('server_url')
@click.argument('server_key')
def main(marcs_for_web_archive, server_key, server_url):
    create_images(marcs_for_web_archive, server_key, server_url)


if __name__ == '__main__':
    main()
