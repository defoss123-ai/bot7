from __future__ import annotations

import hashlib
import hmac
import time
from typing import Any
from urllib.parse import urlencode

import requests


class MexcFuturesClient:
    def __init__(self, api_key: str, api_secret: str, base_url: str) -> None:
        self.api_key = api_key
        self.api_secret = api_secret
        self.base_url = base_url.rstrip("/")
        self.timeout = 10

    def _sign(self, params: dict[str, Any]) -> str:
        query = urlencode(sorted(params.items()))
        return hmac.new(
            self.api_secret.encode("utf-8"),
            query.encode("utf-8"),
            hashlib.sha256,
        ).hexdigest()

    def _headers(self) -> dict[str, str]:
        return {
            "Content-Type": "application/json",
            "ApiKey": self.api_key,
        }

    def _request(
        self,
        method: str,
        path: str,
        params: dict[str, Any] | None = None,
        private: bool = False,
    ) -> dict[str, Any]:
        request_params: dict[str, Any] = params.copy() if params else {}

        if private:
            request_params["req_time"] = int(time.time() * 1000)
            request_params["sign"] = self._sign(request_params)

        url = f"{self.base_url}{path}"
        last_error: Exception | None = None

        for attempt in range(3):
            try:
                if method.upper() == "GET":
                    response = requests.get(
                        url,
                        params=request_params,
                        headers=self._headers() if private else None,
                        timeout=self.timeout,
                    )
                elif method.upper() == "POST":
                    response = requests.post(
                        url,
                        params=request_params,
                        headers=self._headers() if private else None,
                        timeout=self.timeout,
                    )
                elif method.upper() == "DELETE":
                    response = requests.delete(
                        url,
                        params=request_params,
                        headers=self._headers() if private else None,
                        timeout=self.timeout,
                    )
                else:
                    raise Exception(f"Unsupported method: {method}")

                if response.status_code >= 400:
                    raise Exception(
                        f"HTTP {response.status_code}: {response.text}"
                    )

                data = response.json()
                if isinstance(data, dict) and data.get("success") is False:
                    raise Exception(f"API error: {data}")
                if isinstance(data, dict) and "code" in data and data["code"] not in (0, "0"):
                    raise Exception(f"API error code {data['code']}: {data}")
                return data
            except requests.RequestException as exc:
                last_error = exc
                if attempt == 2:
                    break
                time.sleep(1)
            except ValueError as exc:
                raise Exception(f"Invalid JSON response from API: {exc}") from exc

        raise Exception(f"Network error after 3 retries: {last_error}")

    def get_server_time(self) -> dict[str, Any]:
        return self._request("GET", "/api/v1/contract/ping")

    def get_balance(self) -> dict[str, Any]:
        return self._request("GET", "/api/v1/private/account/assets", private=True)

    def get_positions(self) -> dict[str, Any]:
        return self._request("GET", "/api/v1/private/position/open_positions", private=True)

    def set_leverage(self, symbol: str, leverage: int) -> dict[str, Any]:
        return self._request(
            "POST",
            "/api/v1/private/position/change_leverage",
            params={"symbol": symbol, "leverage": leverage},
            private=True,
        )

    def place_order(
        self,
        symbol: str,
        side: str,
        order_type: str,
        quantity: float,
        price: float | None = None,
        stop_price: float | None = None,
    ) -> dict[str, Any]:
        params: dict[str, Any] = {
            "symbol": symbol,
            "side": side,
            "type": order_type,
            "vol": quantity,
        }
        if price is not None:
            params["price"] = price
        if stop_price is not None:
            params["stopLossPrice"] = stop_price

        return self._request(
            "POST",
            "/api/v1/private/order/submit",
            params=params,
            private=True,
        )

    def cancel_order(self, symbol: str, order_id: str) -> dict[str, Any]:
        return self._request(
            "DELETE",
            "/api/v1/private/order/cancel",
            params={"symbol": symbol, "orderId": order_id},
            private=True,
        )

    def get_open_orders(self, symbol: str) -> dict[str, Any]:
        return self._request(
            "GET",
            "/api/v1/private/order/list/open_orders",
            params={"symbol": symbol},
            private=True,
        )

    def get_klines(self, symbol: str, interval: str = "1m", limit: int = 100) -> dict[str, Any]:
        return self._request(
            "GET",
            "/api/v1/contract/kline",
            params={"symbol": symbol, "interval": interval, "limit": limit},
        )

    def check_connection(self) -> float:
        self.get_server_time()
        balance_data = self.get_balance()
        usdt_balance = self._extract_usdt_balance(balance_data)
        if usdt_balance < 10:
            print("WARNING: USDT balance is below 10. Trading is not recommended.")
        return usdt_balance

    @staticmethod
    def _extract_usdt_balance(balance_data: dict[str, Any]) -> float:
        data = balance_data.get("data") if isinstance(balance_data, dict) else None
        if isinstance(data, list):
            for item in data:
                if str(item.get("currency", "")).upper() == "USDT":
                    return float(item.get("availableBalance") or item.get("available") or 0)
        if isinstance(data, dict):
            return float(data.get("availableBalance") or data.get("available") or 0)
        return 0.0
