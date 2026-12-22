"""Small synchronous API client; callers run network work away from the Qt UI thread."""
import json
import os
import platform
from urllib.error import HTTPError, URLError
from urllib.parse import urljoin, urlsplit
from urllib.request import Request, urlopen


class ApiError(RuntimeError):
    def __init__(self, status, payload):
        self.status = status
        self.payload = payload
        detail = payload.get("detail") if isinstance(payload, dict) else None
        if not detail and isinstance(payload, dict):
            detail = next((str(value[0]) for value in payload.values() if isinstance(value, list) and value), None)
        super().__init__(detail or ("Could not reach the WorkSphere API." if status == 0 else f"API request failed ({status})."))


def default_api_url():
    return os.environ.get("WORKSPHERE_API_URL", "http://127.0.0.1:8000/api/v1").rstrip("/")


def _http_transport(method, url, headers, body, timeout):
    encoded = None if body is None else json.dumps(body).encode("utf-8")
    request = Request(url, data=encoded, headers=headers, method=method)
    try:
        with urlopen(request, timeout=timeout) as response:
            payload = response.read()
            status = response.status
    except HTTPError as error:
        payload, status = error.read(), error.code
    except (URLError, TimeoutError, OSError) as error:
        raise ApiError(0, {"detail": "Could not reach the WorkSphere API. Check your connection and try again."}) from error
    if not payload:
        return status, None
    try:
        return status, json.loads(payload.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return status, {"detail": "The API returned an invalid response."}


class ApiClient:
    def __init__(self, base_url=None, transport=None, timeout=10):
        self.base_url = (base_url or default_api_url()).rstrip("/")
        parsed = urlsplit(self.base_url)
        if parsed.scheme not in {"http", "https"} or not parsed.hostname:
            raise ValueError("WORKSPHERE_API_URL must be an absolute HTTP(S) API URL.")
        if parsed.scheme != "https" and parsed.hostname not in {"localhost", "127.0.0.1", "::1"}:
            raise ValueError("Use HTTPS when connecting to a non-local WorkSphere API.")
        self._transport = transport or _http_transport
        self.timeout = timeout
        self.access_token = None
        self.refresh_token = None

    def _send(self, method, path, body=None, authenticated=True):
        headers = {"Accept": "application/json"}
        if body is not None:
            headers["Content-Type"] = "application/json"
        if authenticated and self.access_token:
            headers["Authorization"] = f"Bearer {self.access_token}"
        url = path if path.startswith(("http://", "https://")) else urljoin(self.base_url + "/", path.lstrip("/"))
        status, payload = self._transport(method, url, headers, body, self.timeout)
        return status, payload

    def _request(self, method, path, body=None, authenticated=True, retry=True):
        status, payload = self._send(method, path, body, authenticated)
        if status == 401 and retry and self.refresh_token and path != "/auth/token/refresh/desktop/":
            original = ApiError(status, payload)
            refresh_token = self.refresh_token
            try:
                refresh_status, tokens = self._send(
                    "POST", "/auth/token/refresh/desktop/", {"refresh": refresh_token}, authenticated=False
                )
                if refresh_status >= 400 or not isinstance(tokens, dict) or not tokens.get("access"):
                    self.clear_auth()
                    raise original
                self.access_token = tokens["access"]
                self.refresh_token = tokens.get("refresh", refresh_token)
                return self._request(method, path, body, authenticated, retry=False)
            except ApiError:
                self.clear_auth()
                raise original
        if status >= 400:
            raise ApiError(status, payload)
        return payload

    def clear_auth(self):
        self.access_token = None
        self.refresh_token = None

    def login(self, email, password):
        tokens = self._request("POST", "/auth/token/desktop/", {"email": email, "password": password}, authenticated=False, retry=False)
        if not isinstance(tokens, dict) or not tokens.get("access") or not tokens.get("refresh"):
            raise ApiError(502, {"detail": "The API did not return a complete sign-in session."})
        self.access_token = tokens["access"]
        self.refresh_token = tokens["refresh"]
        return tokens

    def _list_all(self, path):
        items, next_path, visited = [], path, set()
        while next_path and next_path not in visited:
            visited.add(next_path)
            payload = self._request("GET", next_path)
            if isinstance(payload, list):
                items.extend(payload)
                break
            items.extend(payload.get("results", []))
            next_path = payload.get("next")
        return items

    def list_organizations(self):
        return self._list_all("/organizations/")

    def list_devices(self, organization_id):
        return self._list_all(f"/organizations/{organization_id}/devices/")

    def register_device(self, organization_id, installation_id, name, device_platform):
        return self._request("POST", f"/organizations/{organization_id}/devices/", {
            "installation_id": installation_id, "name": name, "platform": device_platform,
        })

    def get_current_work_session(self, organization_id):
        return self._request("GET", f"/organizations/{organization_id}/work-sessions/current/")

    def start_work_session(self, organization_id, device_id):
        return self._request("POST", f"/organizations/{organization_id}/work-sessions/start/", {"device_id": device_id})

    def stop_work_session(self, organization_id, session_id):
        return self._request("POST", f"/organizations/{organization_id}/work-sessions/{session_id}/stop/", {})

    def sync_activity_events(self, organization_id, device_id, session_id, events):
        return self._request("POST", f"/organizations/{organization_id}/activity-events/batch/", {
            "device_id": device_id, "session_id": session_id, "events": events,
        })

    def list_my_activity_events(self, organization_id):
        return self._list_all(f"/organizations/{organization_id}/activity-events/me/")

    def logout(self):
        refresh = self.refresh_token
        try:
            if refresh:
                return self._request("POST", "/auth/logout/", {"refresh": refresh}, retry=False)
            return None
        finally:
            self.clear_auth()


def current_platform_key():
    system = platform.system().lower()
    return {"darwin": "MACOS", "windows": "WINDOWS", "linux": "LINUX"}.get(system, "OTHER")
