"""Reuse the backed-up, permission-checked installer for the 0022 welcome update."""

import install_ai_chat as installer

if __name__ == "__main__":
    installer.SCHEMA_REVISION = "0022_welcome_notice"
    installer.ACCEPTED_REVISIONS = installer.ACCEPTED_REVISIONS | {"0022_welcome_notice"}
    installer.READY_LABEL = "WELCOME_UPDATE_READY"
    installer.cli()
