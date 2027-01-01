# Contributing

GridAI Validation Lab is an educational and research benchmark using synthetic battery-inverter simulations. Contributions should improve reproducibility, tests, documentation, numerical methods, or code quality. Do not submit real utility network data, credentials, proprietary material, or recommendations for operating actual power equipment.

## Before proposing changes

1. Use Python 3.12 and the pinned requirements.
2. Run the quick tests:
   ```sh
   python v4/contracts.py --out results/contracts
   python tests/test_governor.py
   ```
3. For changes to the simulation or solver, run the full synthetic matrix in an unused destination:
   ```sh
   python v4/run.py --output results/matrix --workers 2
   ```
4. Explain the scientific assumption, expected behavior, numeric tolerances, and changes to any archived example evidence. Report negative results, not only improvements.

For reproducibility issues include Python/NumPy/SciPy versions, the command, case, solver and exact error. A passing numerical test does not establish physical accuracy. State how a proposed patch was produced, including any material tool assistance, and inspect it independently.
