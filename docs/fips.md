# Rawfile LocalPV FIPS compliance analysis

This document summarizes the [FIPS 140-3] compliance status of the Rawfile LocalPV rock on Ubuntu 24.04 (`noble`), covering its OpenSSL linkage, non-cryptographic hashing, and build requirements.

> **Note:** Pebble is not built in a FIPS-compliant way yet. Update this document once it is.

## Abbreviations

- **Federal Information Processing Standards (FIPS)**: U.S. government standards for cryptographic modules.

## FIPS compliance status

The rock builds on `ubuntu@24.04` (`noble`) and stages Ubuntu Pro's `openssl-fips-module-3` and `openssl` packages (OpenSSL 3.0.13, NIST `#5115`). Python 3.12's `_ssl` extension links dynamically against this FIPS-validated `libssl.so.3` and `libcrypto.so.3`, covering Kubernetes API TLS traffic.

Rawfile LocalPV computes MD5 digests in `rawfile/utils/task_manager.py` (`TaskManager.hash_task_info`) purely as deterministic non-cryptographic task identifiers. That call sets `usedforsecurity=False` (shipped in upstream `v0.16.0`, commit `a3184aa8`) so it continues to run under OpenSSL 3 FIPS mode without raising `ValueError`. No other non-FIPS built-in hashes are used.

To verify that Python links to the rock's OpenSSL shared libraries, run inside the container:

```bash
python3 -c 'import _ssl, ssl; print(_ssl.__file__, ssl.OPENSSL_VERSION)'
```

The `_ssl` module resolves to `/usr/lib/python3.12/lib-dynload/_ssl.cpython-312-<arch>-linux-gnu.so` and links against `/usr/lib/<arch>-linux-gnu/libssl.so.3` and `libcrypto.so.3`.

The rock stages the FIPS OpenSSL packages directly in `rockcraft.yaml` (see [this discourse post]):

```yaml
parts:
  openssl:
    plugin: nil
    stage-packages:
      - openssl-fips-module-3
      - openssl
```

### Building in FIPS mode

Prerequisites:

- A `rockcraft` version supporting Ubuntu Pro services (see [this discourse post]).
- Ubuntu Pro attached on the builder with `fips-updates` enabled (handled automatically in CI via `canonical/k8s-workflows`).

Build command:

```bash
sudo rockcraft pack --pro=fips-updates
```

### Future work

- Build `grpcio` with `GRPC_PYTHON_BUILD_SYSTEM_OPENSSL=1` against system `libssl-dev` if full gRPC OpenSSL linkage is required (currently Rawfile's CSI socket is local Unix and internal gRPC uses plaintext token auth, while TLS uses Python `_ssl`).
- Move `build-base` to `ubuntu@26.04` with native Python 3.14 once Ubuntu Pro `fips-updates` ships for Resolute.
- Use a custom Python build configured with `--without-builtin-hashlib-hashes` if stricter runtime enforcement is required.

<!-- LINKS -->

[FIPS 140-3]: https://nvlpubs.nist.gov/nistpubs/FIPS/NIST.FIPS.140-3.pdf
[this discourse post]: https://discourse.ubuntu.com/t/build-rocks-with-ubuntu-pro-services/57578
