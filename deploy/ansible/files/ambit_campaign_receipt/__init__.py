"""Observe Hermes provider and tool lifecycle without registering a terminal backend."""
from src.ambit import isc_campaign_shell_agent as campaign


def register(ctx):
    def before(**fields):
        campaign.ACTIVE.before(**fields)

    def after(**fields):
        campaign.ACTIVE.after(**fields)

    def returned(**fields):
        campaign.ACTIVE.receipts.returned(**fields)

    def error(**fields):
        campaign.ACTIVE.provider_error(**fields)

    ctx.register_hook("pre_api_request", before)
    ctx.register_hook("post_api_request", after)
    ctx.register_hook("post_tool_call", returned)
    ctx.register_hook("api_request_error", error)
