#!/usr/bin/env python3
"""
Shiprocket Courier Variant Tester
=================================
Automates the full testing flow for courier variants:
  1. Fetch pickup locations
  2. Create order with matching pincode
  3. Check serviceability for target courier
  4. Assign AWB (skip with --dry-run)
  5. Generate reports (JSON, Text, HTML)

Usage:
  python3 test_courier.py                              # Test all variants
  python3 test_courier.py -v "Delhivery MSP Brand"     # Test specific variant
  python3 test_courier.py --courier-id 643              # Test by courier ID
  python3 test_courier.py --dry-run                     # Skip AWB assignment
  python3 test_courier.py --verbose                     # Debug output
  python3 test_courier.py --no-cleanup                  # Don't cancel test orders
  python3 test_courier.py --no-report                   # Skip report generation
"""

import argparse
import logging
import sys
from datetime import datetime

from shiprocket.config import load_config
from shiprocket.runner import run_all_tests
from shiprocket.reporter import generate_reports, print_summary, get_summary


# ANSI colors for console
class Colors:
    RESET = "\033[0m"
    RED = "\033[91m"
    GREEN = "\033[92m"
    YELLOW = "\033[93m"
    BLUE = "\033[94m"
    BOLD = "\033[1m"
    DIM = "\033[2m"


class ColoredFormatter(logging.Formatter):
    """Colored log formatter for console output."""

    LEVEL_COLORS = {
        logging.DEBUG: Colors.DIM,
        logging.INFO: "",
        logging.WARNING: Colors.YELLOW,
        logging.ERROR: Colors.RED,
    }

    def format(self, record):
        color = self.LEVEL_COLORS.get(record.levelno, "")
        msg = super().format(record)
        if color:
            return f"{color}{msg}{Colors.RESET}"
        return msg


def setup_logging(verbose=False, quiet=False):
    """Configure logging with colored console output."""
    root = logging.getLogger()
    root.setLevel(logging.DEBUG)

    # Clear existing handlers
    root.handlers.clear()

    # Console handler
    console = logging.StreamHandler(sys.stdout)
    if verbose:
        console.setLevel(logging.DEBUG)
    elif quiet:
        console.setLevel(logging.WARNING)
    else:
        console.setLevel(logging.INFO)

    formatter = ColoredFormatter("%(message)s")
    console.setFormatter(formatter)
    root.addHandler(console)


def parse_args():
    parser = argparse.ArgumentParser(
        description="Shiprocket Courier Variant Tester",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  %(prog)s                                 Test all variants in config
  %(prog)s -v "Delhivery MSP Brand"        Test a specific variant by name
  %(prog)s --courier-id 643 607            Test specific courier IDs
  %(prog)s --dry-run                       Skip AWB assignment step
  %(prog)s --verbose                       Show debug-level output
  %(prog)s --no-cleanup                    Don't cancel test orders after run
        """,
    )
    parser.add_argument("-c", "--config", default="config.json", help="Path to config file (default: config.json)")
    parser.add_argument("-v", "--variant", nargs="+", help="Test only these variant names")
    parser.add_argument("--courier-id", type=int, nargs="+", help="Test only these courier IDs")
    parser.add_argument("--dry-run", action="store_true", help="Run through serviceability but skip AWB assignment")
    parser.add_argument("--verbose", action="store_true", help="Enable debug-level logging")
    parser.add_argument("--quiet", action="store_true", help="Only show warnings and summary")
    parser.add_argument("--no-report", action="store_true", help="Skip report generation")
    parser.add_argument("--no-cleanup", action="store_true", help="Don't cancel test orders after run")
    parser.add_argument("--report-dir", default="reports", help="Directory for reports (default: reports)")
    parser.add_argument("--check-pincodes", action="store_true", help="Check which variant pincodes have verified pickup locations (no tests run)")
    return parser.parse_args()


def main():
    args = parse_args()
    setup_logging(verbose=args.verbose, quiet=args.quiet)
    logger = logging.getLogger(__name__)

    logger.info(f"{Colors.BOLD}{'='*65}")
    logger.info(f"  SHIPROCKET COURIER VARIANT TESTER")
    logger.info(f"  Started: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    if args.dry_run:
        logger.info(f"  Mode: DRY-RUN (AWB assignment will be skipped)")
    logger.info(f"{'='*65}{Colors.RESET}")

    # Load config
    config = load_config(args.config)

    # Filter variants if specified
    variants = config["courier_variants"]
    if args.variant:
        names_lower = [n.lower() for n in args.variant]
        variants = [v for v in variants if v["name"].lower() in names_lower]
        if not variants:
            logger.error(f"No matching variants found for: {args.variant}")
            logger.info(f"Available: {[v['name'] for v in config['courier_variants']]}")
            sys.exit(1)
    elif args.courier_id:
        variants = [v for v in variants if v["courier_id"] in args.courier_id]
        if not variants:
            logger.error(f"No matching variants found for courier IDs: {args.courier_id}")
            logger.info(f"Available: {[(v['name'], v['courier_id']) for v in config['courier_variants']]}")
            sys.exit(1)

    # Check pincodes mode
    if args.check_pincodes:
        from shiprocket.runner import check_pincodes
        check_pincodes(config, variants)
        sys.exit(0)

    # Run tests
    results, created_orders = run_all_tests(
        config,
        variants=variants,
        dry_run=args.dry_run,
        cleanup=not args.no_cleanup,
    )

    # Print summary
    print_summary(results)

    # Generate reports
    if not args.no_report:
        logger.info("\nGenerating reports...")
        paths = generate_reports(results, report_dir=args.report_dir)
        logger.info(f"\n{Colors.GREEN}Reports saved:{Colors.RESET}")
        for fmt, path in paths.items():
            logger.info(f"  {fmt.upper()}: {path}")

    # Exit code
    summary = get_summary(results)
    sys.exit(1 if summary["failed"] > 0 else 0)


if __name__ == "__main__":
    main()
