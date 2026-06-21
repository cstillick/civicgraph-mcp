"""The `civicgraph` CLI.

M0 ships store + server management (`init-db`, `stats`, `serve`, `version`).
Data commands (`ingest`, `build`, `resolve`, `resolve-name`, `connections`,
`path`, `search`) are wired up as later milestones land.
"""

from __future__ import annotations

import json

import typer

from civicgraph import __version__
from civicgraph.core import db
from civicgraph.core.config import get_settings

app = typer.Typer(
    name="civicgraph",
    help=(
        "A linked money-in-politics knowledge graph "
        "(FEC donations + Senate LDA lobbying + USASpending contracts) as an MCP server."
    ),
    no_args_is_help=True,
    add_completion=False,
)


@app.command()
def version() -> None:
    """Print the civicgraph version."""
    typer.echo(f"civicgraph {__version__}")


@app.command("init-db")
def init_db() -> None:
    """Create (or open) the graph store and initialize an empty schema."""
    settings = get_settings()
    con = db.connect(settings)
    try:
        c = db.counts(con)
    finally:
        con.close()
    typer.echo(f"Initialized graph store at {settings.db_path}")
    typer.echo(json.dumps(c, indent=2))


@app.command()
def stats() -> None:
    """Show row counts for each table in the graph store."""
    con = db.connect()
    try:
        c = db.counts(con)
    finally:
        con.close()
    typer.echo(json.dumps(c, indent=2))


@app.command()
def slices() -> None:
    """List the available bounded data slices."""
    from civicgraph.core.slices import list_slices

    for s in list_slices():
        typer.echo(f"{s.name}  (state={s.state}, cycle={s.cycle}, years={s.years})")
        typer.echo(f"    {s.description}")


@app.command()
def serve() -> None:
    """Run the MCP server over stdio."""
    from civicgraph.server.app import run_stdio

    run_stdio()


if __name__ == "__main__":
    app()
