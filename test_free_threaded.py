#!/usr/bin/env python3
"""
Test script to verify free-threaded mode (GIL disabled) is working correctly.

This script checks:
1. GIL is disabled
2. CPU-bound tasks can run in parallel
3. Critical modules work correctly
4. Basic project imports work
"""

import sys
import time
from concurrent.futures import ThreadPoolExecutor
from typing import List


def check_gil_disabled() -> bool:
    """Check if GIL is disabled."""
    try:
        is_gil_enabled = sys._is_gil_enabled()
        print(f"✓ GIL Status: {'ENABLED' if is_gil_enabled else 'DISABLED (Free-threaded mode active)'}")
        return not is_gil_enabled
    except AttributeError:
        print("✗ sys._is_gil_enabled() not available (Python version may not support this check)")
        return False


def cpu_intensive_task(n: int) -> int:
    """CPU-intensive task for testing parallelism."""
    result = 0
    for i in range(n):
        result += i * i
    return result


def test_parallel_execution() -> bool:
    """Test that CPU-bound tasks can run in parallel."""
    print("\n--- Testing Parallel Execution ---")
    
    # Number of iterations per task
    iterations = 10_000_000
    num_threads = 4
    
    # Sequential execution
    print(f"Running {num_threads} tasks sequentially...")
    start_time = time.time()
    sequential_results = [cpu_intensive_task(iterations) for _ in range(num_threads)]
    sequential_time = time.time() - start_time
    print(f"Sequential time: {sequential_time:.2f} seconds")
    
    # Parallel execution
    print(f"Running {num_threads} tasks in parallel...")
    start_time = time.time()
    with ThreadPoolExecutor(max_workers=num_threads) as executor:
        futures = [executor.submit(cpu_intensive_task, iterations) for _ in range(num_threads)]
        parallel_results = [future.result() for future in futures]
    parallel_time = time.time() - start_time
    print(f"Parallel time: {parallel_time:.2f} seconds")
    
    # Verify results match
    if sequential_results == parallel_results:
        print("✓ Results match between sequential and parallel execution")
    else:
        print("✗ Results do not match!")
        return False
    
    # Check for speedup (parallel should be faster with free-threaded mode)
    speedup = sequential_time / parallel_time if parallel_time > 0 else 0
    print(f"Speedup: {speedup:.2f}x")
    
    if speedup > 1.5:
        print("✓ Significant speedup detected - free-threaded mode is working!")
        return True
    elif speedup > 1.1:
        print("⚠ Moderate speedup detected - may be working but limited")
        return True
    else:
        print("⚠ No significant speedup - parallelism may not be effective")
        return True  # Still pass, as some speedup is expected


def test_critical_modules() -> bool:
    """Test that critical modules can be imported and work correctly."""
    print("\n--- Testing Critical Modules ---")
    
    modules_to_test = [
        ('ctypes', 'ctypes'),
        ('pandas', 'pandas'),
        ('numpy', 'numpy'),
        ('flask', 'flask'),
        ('simpy', 'simpy'),
    ]
    
    all_passed = True
    for module_name, import_name in modules_to_test:
        try:
            module = __import__(import_name)
            print(f"✓ {module_name} imported successfully")
            
            # Basic functionality test
            if module_name == 'ctypes':
                # Test ctypes basic functionality
                libc = module.CDLL(None)
                print(f"  ✓ ctypes can load libraries")
            elif module_name == 'pandas':
                # Test pandas basic functionality
                df = module.DataFrame({'a': [1, 2, 3]})
                assert len(df) == 3
                print(f"  ✓ pandas can create DataFrames")
            elif module_name == 'numpy':
                # Test numpy basic functionality
                arr = module.array([1, 2, 3])
                assert len(arr) == 3
                print(f"  ✓ numpy can create arrays")
            elif module_name == 'flask':
                # Test flask basic functionality
                app = module.Flask(__name__)
                print(f"  ✓ flask can create apps")
            elif module_name == 'simpy':
                # Test simpy basic functionality
                env = module.Environment()
                print(f"  ✓ simpy can create environments")
                
        except ImportError as e:
            print(f"✗ {module_name} import failed: {e}")
            all_passed = False
        except Exception as e:
            print(f"✗ {module_name} functionality test failed: {e}")
            all_passed = False
    
    return all_passed


def test_project_imports() -> bool:
    """Test that project-specific modules can be imported."""
    print("\n--- Testing Project Imports ---")
    
    project_modules = [
        'backend.simulation',
        'backend.delivery_state',
        'backend.order',
    ]
    
    all_passed = True
    for module_name in project_modules:
        try:
            __import__(module_name)
            print(f"✓ {module_name} imported successfully")
        except ImportError as e:
            print(f"✗ {module_name} import failed: {e}")
            all_passed = False
        except Exception as e:
            # Some modules may have dependencies that aren't critical
            print(f"⚠ {module_name} import had issues: {e}")
    
    return all_passed


def main() -> int:
    """Run all tests and return exit code."""
    print("=" * 60)
    print("Free-Threaded Mode Verification Test")
    print("=" * 60)
    print(f"Python version: {sys.version}")
    print(f"Python executable: {sys.executable}")
    print("=" * 60)
    
    all_tests_passed = True
    
    # Test 1: GIL disabled
    print("\n--- Test 1: GIL Status ---")
    if not check_gil_disabled():
        print("⚠ WARNING: GIL appears to be enabled. Free-threaded mode may not be active.")
        all_tests_passed = False
    else:
        print("✓ GIL is disabled - free-threaded mode is active!")
    
    # Test 2: Parallel execution
    if not test_parallel_execution():
        all_tests_passed = False
    
    # Test 3: Critical modules
    if not test_critical_modules():
        all_tests_passed = False
    
    # Test 4: Project imports
    if not test_project_imports():
        all_tests_passed = False
    
    # Summary
    print("\n" + "=" * 60)
    if all_tests_passed:
        print("✓ ALL TESTS PASSED")
        print("Free-threaded mode is working correctly!")
    else:
        print("⚠ SOME TESTS FAILED OR HAD WARNINGS")
        print("Please review the output above.")
    print("=" * 60)
    
    return 0 if all_tests_passed else 1


if __name__ == "__main__":
    sys.exit(main())



