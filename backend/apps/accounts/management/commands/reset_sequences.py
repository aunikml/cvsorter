"""Reset PostgreSQL primary-key sequences after importing a data fixture.

`loaddata` inserts rows with their original primary keys but does not advance
PostgreSQL's sequences. Without resetting them, the next INSERT that relies on
the sequence (e.g. creating a new Django user or processing log row) fails
with a duplicate-key error. The VM asset import script runs this command right
after `loaddata`.
"""

from django.apps import apps
from django.core.management.base import BaseCommand, CommandError
from django.core.management.color import no_style
from django.db import connections


class Command(BaseCommand):
    help = (
        "Reset PostgreSQL ID sequences to the current max(id) of each table. "
        "Run after `manage.py loaddata` on a PostgreSQL database."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "app_labels",
            nargs="*",
            help="Optional app labels to limit the reset (defaults to all apps).",
        )
        parser.add_argument(
            "--database",
            default="default",
            help='Database alias to use (defaults to "default").',
        )

    def handle(self, *app_labels, **options):
        connection = connections[options["database"]]
        if connection.vendor != "postgresql":
            raise CommandError(
                "reset_sequences is only needed for PostgreSQL databases "
                f"(current engine: {connection.vendor})."
            )

        if app_labels:
            try:
                app_configs = [apps.get_app_config(label) for label in app_labels]
            except LookupError as exc:
                raise CommandError(str(exc)) from exc
        else:
            app_configs = list(apps.get_app_configs())

        model_list = []
        for app_config in app_configs:
            model_list.extend(app_config.get_models(include_auto_created=True))

        statements = connection.ops.sequence_reset_sql(no_style(), model_list)
        if not statements:
            self.stdout.write("No sequences to reset.")
            return

        with connection.cursor() as cursor:
            for sql in statements:
                cursor.execute(sql)

        self.stdout.write(
            self.style.SUCCESS(
                f"Reset {len(statements)} PostgreSQL sequence(s)."
            )
        )
