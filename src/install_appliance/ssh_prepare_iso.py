"""Run proxmox-auto-install-assistant prepare-iso on a remote host via SSH.
Detects Linux vs Windows (WSL); on Linux installs tools if missing, on Windows runs via WSL.
"""

import base64
import tempfile
from pathlib import Path

import paramiko

REMOTE_ANSWER_PATH = "/tmp/answer_install_appliance.toml"
PROXMOX_REPO = "deb [arch=amd64] http://download.proxmox.com/debian/pve bookworm pve-no-subscription"


def _exec(client: paramiko.SSHClient, command: str, timeout: int = 120) -> tuple[int, str, str]:
    _stdin, stdout, stderr = client.exec_command(command, timeout=timeout)
    out = stdout.read().decode("utf-8", errors="replace")
    err = stderr.read().decode("utf-8", errors="replace")
    code = stdout.channel.recv_exit_status()
    return code, out, err


def _detect_platform(client: paramiko.SSHClient) -> str | None:
    """Return 'linux', 'wsl', or None if unsupported."""
    code, out, _ = _exec(client, "uname -s 2>/dev/null", timeout=5)
    if code == 0 and out and "Linux" in out:
        return "linux"
    code, out, _ = _exec(client, "wsl -e uname -s 2>nul", timeout=10)
    if code == 0 and out and "Linux" in out:
        return "wsl"
    code, out, _ = _exec(client, "wsl -- uname -s 2>nul", timeout=10)
    if code == 0 and out and "Linux" in out:
        return "wsl"
    return None


def _ensure_tools_linux(client: paramiko.SSHClient) -> tuple[bool, str]:
    """Add Proxmox repo (if needed), apt update, install proxmox-auto-install-assistant xorriso."""
    check_code, _, _ = _exec(client, "which proxmox-auto-install-assistant 2>/dev/null", timeout=5)
    if check_code == 0:
        return True, "proxmox-auto-install-assistant already installed"
    script = (
        "sudo bash -c '"
        "grep -q download.proxmox.com /etc/apt/sources.list /etc/apt/sources.list.d/*.list 2>/dev/null || "
        "echo \"" + PROXMOX_REPO.replace('"', '\\"') + "\" > /etc/apt/sources.list.d/pve.list; "
        "apt-get update -qq && apt-get install -y -qq proxmox-auto-install-assistant xorriso"
        "'"
    )
    code, out, err = _exec(client, script, timeout=180)
    if code != 0:
        return False, err or out or f"Install failed (exit {code})"
    return True, out or "Tools installed"


def _ensure_tools_wsl(client: paramiko.SSHClient) -> tuple[bool, str]:
    """Inside WSL: add repo, apt install."""
    inner = (
        "which proxmox-auto-install-assistant 2>/dev/null || "
        "(grep -q download.proxmox.com /etc/apt/sources.list /etc/apt/sources.list.d/*.list 2>/dev/null || "
        f"echo '{PROXMOX_REPO}' | sudo tee /etc/apt/sources.list.d/pve.list) && "
        "sudo apt-get update -qq && sudo apt-get install -y -qq proxmox-auto-install-assistant xorriso"
    )
    cmd = "wsl -e bash -c " + repr(inner)
    code, out, err = _exec(client, cmd, timeout=180)
    if code != 0:
        return False, err or out or f"WSL install failed (exit {code})"
    return True, out or "WSL: tools installed"


def run_prepare_iso_via_ssh(
    ssh_host: str,
    ssh_user: str,
    ssh_password: str | None,
    ssh_port: int,
    ssh_key_path: str | None,
    remote_source_iso: str,
    remote_output_dir: str,
    answer_source: str,
    answer_http_url: str | None,
    answer_toml: str | None,
) -> tuple[bool, str]:
    """
    SSH to host, detect Linux or Windows (WSL), ensure tools, run prepare-iso.
    answer_source: "http" | "baked"
    Returns (success, message).
    """
    if answer_source not in ("http", "baked"):
        return False, "answer_source must be 'http' or 'baked'"
    if answer_source == "http" and not (answer_http_url or "").strip():
        return False, "answer_http_url required for answer_source=http"
    if answer_source == "baked" and not (answer_toml or "").strip():
        return False, "answer_toml required for answer_source=baked"

    client = paramiko.SSHClient()
    client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    try:
        if ssh_key_path and Path(ssh_key_path).expanduser().is_file():
            client.connect(
                ssh_host,
                port=ssh_port,
                username=ssh_user,
                key_filename=ssh_key_path,
                timeout=15,
            )
        elif ssh_password:
            client.connect(
                ssh_host,
                port=ssh_port,
                username=ssh_user,
                password=ssh_password,
                timeout=15,
            )
        else:
            return False, "Provide ssh_password or ssh_key_path"
    except Exception as e:
        return False, f"SSH connect failed: {e}"

    try:
        platform = _detect_platform(client)
        if not platform:
            return False, "Unsupported: remote must be Linux or Windows with WSL. Install WSL on Windows (wsl --install)."

        if platform == "linux":
            ok, msg = _ensure_tools_linux(client)
        else:
            ok, msg = _ensure_tools_wsl(client)
        if not ok:
            return False, f"Ensure tools: {msg}"

        if answer_source == "baked":
            if platform == "linux":
                sftp = client.open_sftp()
                with tempfile.NamedTemporaryFile(mode="w", suffix=".toml", delete=False, encoding="utf-8") as f:
                    f.write(answer_toml)
                    local_path = f.name
                try:
                    sftp.put(local_path, REMOTE_ANSWER_PATH)
                finally:
                    Path(local_path).unlink(missing_ok=True)
                sftp.close()
            else:
                b64 = base64.b64encode(answer_toml.encode("utf-8")).decode("ascii")
                inner = f"echo {b64!r} | base64 -d > {REMOTE_ANSWER_PATH}"
                code, out, err = _exec(client, "wsl -e bash -c " + repr(inner), timeout=30)
                if code != 0:
                    return False, err or out or "Failed to write answer file in WSL"

        if answer_source == "http":
            inner_cmd = (
                f"cd {remote_output_dir!r} && "
                f"proxmox-auto-install-assistant prepare-iso {remote_source_iso!r} "
                f"--fetch-from http --url {answer_http_url!r}"
            )
        else:
            inner_cmd = (
                f"cd {remote_output_dir!r} && "
                f"proxmox-auto-install-assistant prepare-iso {remote_source_iso!r} "
                f"--fetch-from iso --answer-file {REMOTE_ANSWER_PATH!r}"
            )

        if platform == "wsl":
            cmd = "wsl -e bash -c " + repr(inner_cmd)
        else:
            cmd = inner_cmd

        code, out, err = _exec(client, cmd, timeout=300)
        if code != 0:
            return False, err or out or f"Exit code {code}"
        return True, out or "prepare-iso completed"
    except Exception as e:
        return False, str(e)
    finally:
        try:
            client.close()
        except Exception:
            pass
