from app.api.contract import CONTRACT_PATH, render_contract


def test_committed_contract_matches_the_api() -> None:
    committed = CONTRACT_PATH.read_text(encoding="utf-8")

    assert committed == render_contract(), (
        "contract/openapi.json is out of date. Run `npm run api:generate` and commit the result."
    )
