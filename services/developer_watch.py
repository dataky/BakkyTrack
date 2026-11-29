"""Local identification of accounts known in the current match.

The API stats do not provide the Developer title or the overall presence.
The list must therefore contain primaryIds verified by the user.
"""


def account_key(primary_id):
    """Ignore only the suffix splitscreen of the PrimaryId Stats API."""
    parts = str(primary_id).strip().split("|")
    if len(parts) < 2 or not parts[0] or not parts[1]:
        return ""
    return f"{parts[0].casefold()}|{parts[1].casefold()}"


def parse_developer_accounts(raw):
    """One line per account: Platform."""
    accounts = {}
    for line in str(raw or "").splitlines():
        identifier, _, label = line.partition(";")
        key = account_key(identifier)
        if key:
            accounts[key] = label.strip() or identifier.strip()
    return accounts


def developers_in_match(players, raw):
    accounts = parse_developer_accounts(raw)
    return {
        key: player.get("Name") or label
        for player in players
        if isinstance(player, dict)
        for key in [account_key(player.get("PrimaryId", ""))]
        if key in accounts
        for label in [accounts[key]]
    }
