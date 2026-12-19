# A separate, deliberately wrong version expectation verifies that CTest fails
# the build for a real mismatch. Never change the passing suite or its cache.
cmake_minimum_required(VERSION 3.24)
if(NOT EXISTS "${PROGRAM}")
  message(FATAL_ERROR "Provide the built CLI with -DPROGRAM=<absolute path>")
endif()
set(control "${CMAKE_CURRENT_BINARY_DIR}/build/failure-control")
file(MAKE_DIRECTORY "${control}")
file(WRITE "${control}/CTestTestfile.cmake"
  "add_test(wrong_version \"${CMAKE_COMMAND}\" \"-DPROGRAM=${PROGRAM}\" -DCASE=version -DVERSION=wrong -P \"${CMAKE_CURRENT_LIST_DIR}/cli.cmake\")\n")
execute_process(COMMAND "${CMAKE_CTEST_COMMAND}" --test-dir "${control}" --output-on-failure
  --no-tests=error RESULT_VARIABLE result OUTPUT_VARIABLE log ERROR_VARIABLE error)
if(NOT result STREQUAL "8" OR NOT log MATCHES "Unexpected stdout for version: binaryguard [0-9]")
  message(FATAL_ERROR "Failure control inconclusive: ${result} ${log} ${error}")
endif()
message(STATUS "Verified CTest exit 8 for the deliberately wrong version")
