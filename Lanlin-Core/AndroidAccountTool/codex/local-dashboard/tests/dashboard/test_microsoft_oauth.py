from android_dashboard.microsoft_oauth import OAuthConfig, TokenStore, authorization_url


def test_authorization_url_contains_pkce_flow_inputs(tmp_path):
    config = OAuthConfig("client-id")
    url, state = authorization_url(config)
    assert "client_id=client-id" in url
    assert "response_type=code" in url
    assert state


def test_token_store_round_trip(tmp_path):
    store = TokenStore(tmp_path / "tokens.json")
    store.save("User@Example.com", {"refresh_token": "r"})
    assert store.load("user@example.com")["refresh_token"] == "r"
