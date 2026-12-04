"""The text that is embedded for a policy clause (the admin index step)."""

from app.api.routes.admin_local_policy_versions import embedding_text


def test_the_embedded_text_leaves_out_fee_amounts_and_the_wording_every_fee_row_repeats():
    row = ("Smoking while running the omnibus i. Administrative Service Fee which may be get levied at the breach of the "
           "1000.00 above offence for the first time ii. Administrative Service Fee which may be get levied at the breach "
           "of the 3,000.00 above offence for the second time")
    assert embedding_text("Offences 2024", row) == "Offences 2024: Smoking while running the omnibus"
    # a fine written in a sentence, and an amount per km, are part of the rule and stay
    assert embedding_text("Statute", "liable to a fine not exceeding Rs. 1500 or Rs. 6.50 per km.") == (
        "Statute: liable to a fine not exceeding Rs. 1500 or Rs. 6.50 per km."
    )
