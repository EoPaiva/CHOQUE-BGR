"""Retired entrypoint for the removed aggregate course panel.

Course surfaces are now reconciled by ``TrainingCommands`` as one persistent
message per class. Keeping this file as a hard failure protects operators with
old runbooks from overwriting the current layout.
"""


def main() -> None:
    raise SystemExit(
        "Script aposentado: use a reconciliação de mensagens individuais do bot."
    )


if __name__ == "__main__":
    main()
