"""Minimal Google Sheets API v4 client using a service account."""
from urllib.parse import quote

from django.core.cache import cache

BASE = "https://sheets.googleapis.com/v4/spreadsheets"
SCOPES = ["https://www.googleapis.com/auth/spreadsheets"]


def _header_key(tab):
    return "sheet-header:" + tab.replace(" ", "-")


class SheetsError(Exception):
    pass


def column(index):
    name = ""
    while index:
        index, rem = divmod(index - 1, 26)
        name = chr(65 + rem) + name
    return name


class SheetsClient:
    timeout = 20

    def __init__(self):
        from google.auth.transport.requests import AuthorizedSession
        from google.oauth2 import service_account

        from apps.settings_app.integrations import cfg

        c = cfg()
        try:
            if c.sa_info:
                credentials = service_account.Credentials.from_service_account_info(c.sa_info, scopes=SCOPES)
            else:
                credentials = service_account.Credentials.from_service_account_file(c.sa_file, scopes=SCOPES)
        except (OSError, ValueError, KeyError, TypeError) as exc:
            raise SheetsError(f"Could not read the service account key: {type(exc).__name__}") from exc
        self.session = AuthorizedSession(credentials)
        self.url = f"{BASE}/{quote(c.sheet_id, safe='')}"

    def _call(self, method, path="", **kwargs):
        try:
            response = self.session.request(method, self.url + path, timeout=self.timeout, **kwargs)
        except Exception as exc:
            raise SheetsError(f"Network or authentication error: {type(exc).__name__}: {exc}") from exc
        if not response.ok:
            try:
                message = response.json()["error"]["message"]
            except (ValueError, KeyError, TypeError):
                message = response.text[:200]
            raise SheetsError(f"Google Sheets HTTP {response.status_code}: {message}")
        return response.json()

    @staticmethod
    def _range(tab, cells):
        return "'" + tab.replace("'", "''") + "'!" + cells

    def info(self):
        data = self._call("GET", params={"fields": "properties.title,sheets.properties(sheetId,title)"})
        return data["properties"]["title"], {s["properties"]["title"]: s["properties"]["sheetId"]
                                             for s in data.get("sheets", [])}

    def ensure_tab(self, tab, headers, existing):
        if tab not in existing:
            reply = self._call("POST", ":batchUpdate", json={"requests": [{"addSheet": {"properties": {
                "title": tab, "gridProperties": {"frozenRowCount": 1}}}}]})
            existing[tab] = reply["replies"][0]["addSheet"]["properties"]["sheetId"]
            cache.delete(_header_key(tab))
        # Re-assert headers once a day rather than on every sync, to stay inside API quotas.
        if not cache.get(_header_key(tab)):
            self.write(tab, {1: headers})
            cache.set(_header_key(tab), 1, 86400)

    def keys(self, tab):
        """{key: row number} from column A, excluding the header."""
        data = self._call("GET", f"/values/{quote(self._range(tab, 'A:A'), safe='')}")
        return {row[0]: number for number, row in enumerate(data.get("values", []), 1) if row and number > 1}

    def write(self, tab, rows):
        """rows: {row number: cells}. RAW input means user text is never evaluated as a formula."""
        if rows:
            self._call("POST", "/values:batchUpdate", json={"valueInputOption": "RAW", "data": [
                {"range": self._range(tab, f"A{n}:{column(len(cells))}{n}"), "values": [cells]}
                for n, cells in rows.items()]})

    def append(self, tab, rows):
        if rows:
            self._call("POST", f"/values/{quote(self._range(tab, 'A1'), safe='')}:append",
                       params={"valueInputOption": "RAW", "insertDataOption": "INSERT_ROWS"}, json={"values": rows})

    def delete_rows(self, sheet_id, numbers):
        if numbers:
            self._call("POST", ":batchUpdate", json={"requests": [
                {"deleteDimension": {"range": {"sheetId": sheet_id, "dimension": "ROWS",
                                               "startIndex": n - 1, "endIndex": n}}}
                for n in sorted(numbers, reverse=True)]})


class ScriptClient:
    """Talks to the small Google Apps Script the owner pastes into their own sheet (docs: Settings > Integrations).

    Same methods as SheetsClient, so the sync code does not care which one it gets.
    """
    timeout = 60

    def __init__(self):
        from apps.settings_app.integrations import SCRIPT_URL_RE, cfg

        c = cfg()
        if not SCRIPT_URL_RE.match(c.script_url):
            raise SheetsError("The connector link is not valid. It must look like https://script.google.com/.../exec.")
        self.url, self.secret = c.script_url, c.script_secret

    def _call(self, action, **payload):
        import json

        import requests

        body = json.dumps({"secret": self.secret, "action": action, **payload})
        try:
            response = requests.post(self.url, data=body.encode(), timeout=self.timeout,
                                     headers={"Content-Type": "text/plain;charset=utf-8"})
        except requests.RequestException as exc:
            raise SheetsError(f"Could not reach Google: {type(exc).__name__}") from exc
        try:
            data = response.json()
        except ValueError:
            raise SheetsError("Google did not open the connector. When deploying, choose 'Who has access: Anyone' "
                              "and 'Execute as: Me', then paste the new Web app link.") from None
        if not data.get("ok"):
            raise SheetsError(f"Connector error: {data.get('error', 'unknown')}"[:300])
        return data

    def info(self):
        data = self._call("info")
        return data["title"], {t["title"]: t["id"] for t in data["tabs"]}

    def ensure_tab(self, tab, headers, existing):
        refresh = tab not in existing or not cache.get(_header_key(tab))
        data = self._call("ensure_tab", tab=tab, headers=headers if refresh else None)
        existing[tab] = data["id"]
        if refresh:
            cache.set(_header_key(tab), 1, 86400)

    def keys(self, tab):
        return self._call("keys", tab=tab)["keys"]

    def write(self, tab, rows):
        if rows:
            self._call("write", tab=tab, rows={str(n): cells for n, cells in rows.items()})

    def append(self, tab, rows):
        if rows:
            self._call("append", tab=tab, rows=rows)

    def delete_rows(self, sheet_id, numbers):
        if numbers:
            self._call("delete_rows", sheet_id=sheet_id, numbers=sorted(numbers))


def make_client():
    from apps.settings_app.integrations import cfg

    return ScriptClient() if cfg().sheets_mode == "script" else SheetsClient()
