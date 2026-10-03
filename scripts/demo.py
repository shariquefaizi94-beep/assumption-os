#!/usr/bin/env python3
"""Demo script for AssumptionOS.

Runs the full pipeline on the sample-system repository:
1. Ingest and parse files
2. Build knowledge graph
3. Display discovered evidence
4. Show architecture components
"""

import sys
from pathlib import Path

# Add src to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from src.ingestion.repository import RepositoryIngestion
from src.parsers.java.parser import JavaParser
from src.parsers.sql.parser import SQLParser
from src.parsers.config.parser import ConfigParser
from src.graph.knowledge_graph import KnowledgeGraph
from src.observability.logging import configure_logging


def main():
    """Run the demo."""
    configure_logging(log_level="INFO")
    
    print("=" * 60)
    print("AssumptionOS Demo")
    print("Core Principle: AI may propose, evidence must prove")
    print("=" * 60)
    print()
    
    # Path to sample system
    sample_path = Path(__file__).parent.parent / "examples" / "sample-system"
    
    if not sample_path.exists():
        print(f"❌ Sample system not found at: {sample_path}")
        return 1
    
    print(f"📁 Analyzing: {sample_path}")
    print()
    
    # Step 1: Ingestion
    print("Step 1: Repository Ingestion")
    print("-" * 40)
    
    ingestion = RepositoryIngestion()
    repo_info = ingestion.ingest(str(sample_path))
    files = repo_info.files
    
    print(f"  Files found: {len(files)}")
    for f in files[:10]:
        print(f"    - {f.path}")
    if len(files) > 10:
        print(f"    ... and {len(files) - 10} more")
    print()
    
    # Step 2: Parse files
    print("Step 2: Parsing")
    print("-" * 40)
    
    java_parser = JavaParser()
    sql_parser = SQLParser()
    config_parser = ConfigParser()
    
    java_results = []
    sql_results = []
    config_results = []
    
    for f in files:
        try:
            content = Path(f.absolute_path).read_text()
            if f.extension == ".java":
                result = java_parser.parse(content, f.path)
                java_results.append(result)
            elif f.extension == ".sql":
                result = sql_parser.parse(content, f.path)
                sql_results.append(result)
            elif f.extension in (".yml", ".yaml", ".json", ".properties"):
                result = config_parser.parse(content, f.path)
                config_results.append(result)
        except Exception as e:
            print(f"  ⚠️  Error parsing {f.path}: {e}")
    
    print(f"  Java files parsed: {len(java_results)}")
    print(f"  SQL files parsed: {len(sql_results)}")
    print(f"  Config files parsed: {len(config_results)}")
    print()
    
    # Show some parsing results
    print("  Java classes found:")
    for jr in java_results:
        for cls in jr.classes:
            annotations = [a.name for a in cls.annotations]
            ann_str = f" [{', '.join(annotations)}]" if annotations else ""
            print(f"    - {cls.qualified_name}{ann_str}")
    print()
    
    # Step 3: Build knowledge graph
    print("Step 3: Building Knowledge Graph")
    print("-" * 40)
    
    kg = KnowledgeGraph()
    kg.build_from_parse_results(java_results, sql_results, config_results)
    
    stats = kg.stats()
    print(f"  Components: {stats['architecture']['components']}")
    print(f"  Relationships: {stats['architecture']['relationships']}")
    print(f"  Evidence items: {stats['evidence']['total']}")
    print()
    
    # Step 4: Show evidence
    print("Step 4: Evidence Discovered")
    print("-" * 40)
    
    evidence_stats = stats['evidence']
    print(f"  By type:")
    for etype, count in evidence_stats.get('by_type', {}).items():
        print(f"    - {etype}: {count}")
    print()
    
    # Show sample evidence
    print("  Sample evidence items:")
    for evidence in list(kg.evidence_store.all())[:5]:
        print(f"    [{evidence.evidence_type.value}] {evidence.description[:60]}...")
        print(f"      Location: {evidence.location}")
    print()
    
    # Step 5: Architecture components
    print("Step 5: Architecture Components")
    print("-" * 40)
    
    components_by_type = {}
    for comp in kg.architecture.components.values():
        ctype = comp.component_type.value
        if ctype not in components_by_type:
            components_by_type[ctype] = []
        components_by_type[ctype].append(comp.name)
    
    for ctype, names in components_by_type.items():
        print(f"  {ctype}:")
        for name in names[:5]:
            print(f"    - {name}")
        if len(names) > 5:
            print(f"    ... and {len(names) - 5} more")
    print()
    
    # Summary
    print("=" * 60)
    print("Demo Complete!")
    print("=" * 60)
    print()
    print("Next steps:")
    print("  1. Start API: uvicorn apps.api.main:app --reload")
    print("  2. Discover assumptions: POST /api/v1/assumptions/discover")
    print("     (requires OPENAI_API_KEY or ANTHROPIC_API_KEY)")
    print("  3. Verify invariants: POST /api/v1/verify")
    print()
    
    return 0


if __name__ == "__main__":
    sys.exit(main())
