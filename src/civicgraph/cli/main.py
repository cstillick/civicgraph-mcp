"""The `civicgraph` CLI.

M0 ships store + server management (`init-db`, `stats`, `serve`, `version`).
Data commands (`ingest`, `build`, `resolve`, `resolve-name`, `connections`,
`path`, `search`) are wired up as later milestones land.
"""

from __future__ import annotations

import json
from datetime import date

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


def _get_slice_or_exit(name: str):
    from civicgraph.core.slices import get_slice

    try:
        return get_slice(name)
    except KeyError as exc:
        typer.echo(str(exc).strip("\"'"), err=True)
        raise typer.Exit(1) from None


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
def ingest(
    slice_name: str = typer.Option("oklahoma-2024", "--slice", help="Slice to ingest."),
    live: bool = typer.Option(
        False, "--live", help="Fetch from live APIs (needs keys). Default: committed samples."
    ),
    as_of: str = typer.Option(
        "", "--as-of", help="Provenance date for edges (YYYY-MM-DD). Default: today."
    ),
) -> None:
    """Ingest a slice into the staging table (offline samples by default)."""
    from civicgraph.ingest import ingest_slice

    settings = get_settings()
    slc = _get_slice_or_exit(slice_name)
    con = db.connect(settings)
    try:
        counts = ingest_slice(
            con, slc, as_of=as_of or date.today().isoformat(), live=live, settings=settings
        )
    finally:
        con.close()
    typer.echo(f"Ingested slice '{slice_name}'" + (" (live)" if live else " (samples)"))
    typer.echo(json.dumps(counts, indent=2))


@app.command()
def build() -> None:
    """Build the single-source graph (nodes + edges) from staging."""
    from civicgraph.graph.build import build_graph

    con = db.connect()
    try:
        counts = build_graph(con)
    finally:
        con.close()
    typer.echo("Built graph from staging:")
    typer.echo(json.dumps(counts, indent=2))


@app.command()
def resolve() -> None:
    """Run entity resolution over the built graph (merges cross-source entities)."""
    from civicgraph.resolve.merge import resolve as run_resolve

    con = db.connect()
    try:
        summary = run_resolve(con)
    finally:
        con.close()
    typer.echo("Resolution complete:")
    typer.echo(json.dumps(summary, indent=2))


@app.command("resolve-name")
def resolve_name(
    name: str = typer.Argument(..., help="Name or organization to resolve."),
    state: str = typer.Option("", "--state", help="State hint, e.g. OK."),
    employer: str = typer.Option("", "--employer", help="Employer/firm hint."),
    kind: str = typer.Option("", "--kind", help="person|org|committee|candidate|agency."),
) -> None:
    """Resolve a name to a canonical entity, with confidence and the features."""
    from civicgraph.resolve.merge import resolve_entity

    hints = {k: v for k, v in {"state": state, "employer": employer, "kind": kind}.items() if v}
    con = db.connect()
    try:
        result = resolve_entity(con, name, hints)
    finally:
        con.close()
    typer.echo(json.dumps(result.model_dump(), indent=2))


@app.command()
def profile(entity_id: str = typer.Argument(..., help="Canonical entity id.")) -> None:
    """Show an entity profile: aliases, sources, and sourced edges by type."""
    from civicgraph.graph.query import entity_profile

    con = db.connect()
    try:
        result = entity_profile(con, entity_id)
    finally:
        con.close()
    typer.echo(json.dumps(result or {"entity_id": entity_id, "found": False}, indent=2))


@app.command()
def connections(
    entity_id: str = typer.Argument(..., help="Canonical entity id."),
    hops: int = typer.Option(1, "--hops", help="Traversal depth."),
    types: str = typer.Option("", "--types", help="Comma-separated edge types to follow."),
) -> None:
    """Show neighboring entities within N hops, optionally filtered by edge type."""
    from civicgraph.graph.query import connections as run_connections

    type_list = [t.strip() for t in types.split(",") if t.strip()] or None
    con = db.connect()
    try:
        result = run_connections(con, entity_id, hops=hops, types=type_list)
    finally:
        con.close()
    typer.echo(json.dumps(result, indent=2))


@app.command()
def path(
    entity_a: str = typer.Argument(..., help="Start entity id."),
    entity_b: str = typer.Argument(..., help="End entity id."),
    max_hops: int = typer.Option(4, "--max-hops", help="Maximum path length."),
) -> None:
    """Find the shortest sourced path between two entities."""
    from civicgraph.graph.query import path_between

    con = db.connect()
    try:
        result = path_between(con, entity_a, entity_b, max_hops=max_hops)
    finally:
        con.close()
    typer.echo(json.dumps(result, indent=2))


@app.command()
def search(
    query: str = typer.Argument(..., help="Text to search for."),
    limit: int = typer.Option(10, "--limit", help="Max results."),
) -> None:
    """Full-text search across entity names and aliases."""
    from civicgraph.graph.query import search as run_search

    con = db.connect()
    try:
        result = run_search(con, query, limit=limit)
    finally:
        con.close()
    typer.echo(json.dumps(result, indent=2))


@app.command("eval")
def eval_cmd(
    slice_name: str = typer.Option("oklahoma-2024", "--slice", help="Slice to evaluate."),
) -> None:
    """Measure resolution quality (precision/recall/F1) on the labeled gold set."""
    from civicgraph.eval import evaluate
    from civicgraph.graph.build import build_graph
    from civicgraph.ingest import ingest_slice
    from civicgraph.resolve.merge import resolve as run_resolve

    slc = _get_slice_or_exit(slice_name)
    con = db.connect()
    try:
        ingest_slice(con, slc, as_of=date.today().isoformat())
        build_graph(con)
        run_resolve(con)
        metrics = evaluate(con)
    finally:
        con.close()
    rows = metrics.pop("rows")
    typer.echo(json.dumps(metrics, indent=2))
    typer.echo("\nPer-pair:")
    for r in rows:
        typer.echo(
            f"  {r['outcome']:2}  conf={r['confidence']:.3f}  "
            f"gold={'same' if r['gold_same'] else 'diff'}  {r['a']} <-> {r['b']}"
        )


@app.command()
def serve() -> None:
    """Run the MCP server over stdio."""
    from civicgraph.server.app import run_stdio

    run_stdio()


if __name__ == "__main__":
    app()
