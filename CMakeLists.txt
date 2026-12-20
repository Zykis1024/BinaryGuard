cmake_minimum_required(VERSION 3.24)
project(BinaryGuard VERSION 0.5.0 LANGUAGES C CXX)

include(CTest)
include(GNUInstallDirs)
option(BINARYGUARD_SANITIZE "Enable ASan and UBSan for project targets" OFF)
set(CMAKE_CXX_EXTENSIONS OFF)
set(CMAKE_EXPORT_COMPILE_COMMANDS ON)

if(APPLE)
  # Homebrew keeps versioned LLVM kegs outside the default search path.
  list(APPEND CMAKE_PREFIX_PATH /opt/homebrew/opt/llvm@18 /usr/local/opt/llvm@18
       /opt/homebrew /usr/local)
  if(NOT OPENSSL_ROOT_DIR AND NOT DEFINED ENV{OPENSSL_ROOT_DIR})
    find_path(OPENSSL_ROOT_DIR include/openssl/evp.h
      HINTS /opt/homebrew/opt/openssl /usr/local/opt/openssl)
  endif()
endif()
find_package(LLVM CONFIG REQUIRED HINTS /usr/lib/llvm-18/lib/cmake/llvm)
if(NOT LLVM_VERSION_MAJOR EQUAL 18)
  message(FATAL_ERROR "BinaryGuard needs LLVM 18. Set LLVM_DIR to llvm-config-18 --cmakedir.")
endif()
find_package(OpenSSL 3 REQUIRED COMPONENTS Crypto)
find_package(nlohmann_json 3.11 CONFIG REQUIRED)
message(STATUS "BinaryGuard ${PROJECT_VERSION} | LLVM ${LLVM_PACKAGE_VERSION} | Crypto ${OPENSSL_VERSION} | JSON ${nlohmann_json_VERSION}")

add_library(bg_options INTERFACE)
target_compile_features(bg_options INTERFACE cxx_std_20)
target_compile_options(bg_options INTERFACE -Wall -Wextra -Wpedantic -Werror -Wconversion -Wshadow)
if(BINARYGUARD_SANITIZE)
  if(NOT CMAKE_CXX_COMPILER_ID MATCHES "Clang|GNU")
    message(FATAL_ERROR "Sanitizers require Clang or GCC")
  endif()
  target_compile_options(bg_options INTERFACE -fsanitize=address,undefined
    -fno-sanitize-recover=all -fno-omit-frame-pointer)
  target_link_options(bg_options INTERFACE -fsanitize=address,undefined)
endif()

configure_file(cmake/version.hpp.in generated/binaryguard/version.hpp @ONLY)
add_library(binaryguard_core STATIC src/abi.cpp src/core.cpp src/elf.cpp src/identity.cpp src/snapshot.cpp src/policy.cpp src/audit.cpp src/scan.cpp)
add_library(BinaryGuard::core ALIAS binaryguard_core)
target_compile_features(binaryguard_core PUBLIC cxx_std_20)
target_include_directories(binaryguard_core PUBLIC include "${CMAKE_CURRENT_BINARY_DIR}/generated")
target_include_directories(binaryguard_core SYSTEM PRIVATE ${LLVM_INCLUDE_DIRS})
target_link_libraries(binaryguard_core PRIVATE bg_options LLVMObject OpenSSL::Crypto
  nlohmann_json::nlohmann_json)

add_executable(binaryguard app/main.cpp)
target_link_libraries(binaryguard PRIVATE BinaryGuard::core bg_options)
if(CMAKE_SYSTEM_NAME STREQUAL "Linux")
  target_compile_options(bg_options INTERFACE -fstack-protector-strong)
  target_link_options(binaryguard PRIVATE -pie -Wl,-z,relro,-z,now,-z,noexecstack)
  set_target_properties(binaryguard binaryguard_core PROPERTIES POSITION_INDEPENDENT_CODE ON)
endif()
install(TARGETS binaryguard RUNTIME DESTINATION ${CMAKE_INSTALL_BINDIR})

if(BUILD_TESTING)
  find_package(Python3 3.9 REQUIRED COMPONENTS Interpreter)
  add_test(NAME scan.budget COMMAND "${Python3_EXECUTABLE}" -I
    "${CMAKE_CURRENT_SOURCE_DIR}/tests/budget.py" "$<TARGET_FILE:binaryguard>")
  set_tests_properties(scan.budget PROPERTIES TIMEOUT 60)
  add_test(NAME abi.layout COMMAND "${Python3_EXECUTABLE}" -I
    "${CMAKE_CURRENT_SOURCE_DIR}/tests/abi.py" "$<TARGET_FILE:binaryguard>")
  add_executable(policy_tests tests/policy.cpp)
  target_include_directories(policy_tests SYSTEM PRIVATE ${LLVM_INCLUDE_DIRS})
  target_link_libraries(policy_tests PRIVATE BinaryGuard::core bg_options)
  add_test(NAME policy.rules COMMAND policy_tests "${CMAKE_CURRENT_SOURCE_DIR}/policies/modelshield-v1.json")
  add_test(NAME policy.invalid COMMAND "${Python3_EXECUTABLE}" -I
    "${CMAKE_CURRENT_SOURCE_DIR}/tests/policy_matrix.py" "$<TARGET_FILE:binaryguard>" invalid)
  foreach(case IN ITEMS process publication)
    add_test(NAME audit.${case} COMMAND "${Python3_EXECUTABLE}" -I
      "${CMAKE_CURRENT_SOURCE_DIR}/tests/audit_contract.py" "$<TARGET_FILE:binaryguard>" "${case}")
    set_tests_properties(audit.${case} PROPERTIES TIMEOUT 30)
  endforeach()
  add_test(NAME joint.evidence COMMAND "${Python3_EXECUTABLE}" -I
    "${CMAKE_CURRENT_SOURCE_DIR}/tests/joint_record.py")
  add_test(NAME benchmark.evidence COMMAND "${Python3_EXECUTABLE}" -I
    "${CMAKE_CURRENT_SOURCE_DIR}/tests/evidence.py")
  add_executable(snapshot_tests tests/snapshot.cpp)
  target_include_directories(snapshot_tests PRIVATE src)
  target_link_libraries(snapshot_tests PRIVATE BinaryGuard::core bg_options)
  add_test(NAME snapshot.pin_and_publish COMMAND snapshot_tests)
  add_executable(audit_cycles tests/audit_cycles.cpp)
  target_link_libraries(audit_cycles PRIVATE BinaryGuard::core bg_options)
  add_test(NAME audit.cycles COMMAND "${Python3_EXECUTABLE}" -I
    "${CMAKE_CURRENT_SOURCE_DIR}/tests/limits.py" "$<TARGET_FILE:binaryguard>"
    "$<TARGET_FILE:audit_cycles>")
  set_tests_properties(audit.cycles PROPERTIES TIMEOUT 150)
  add_test(NAME scan.evidence COMMAND "${Python3_EXECUTABLE}" -I
    "${CMAKE_CURRENT_SOURCE_DIR}/tools/scan_benchmark.py" --replay
    "${CMAKE_CURRENT_SOURCE_DIR}/experiments/scan/linux-arm64.json")
  add_test(NAME scan.invalid COMMAND "${Python3_EXECUTABLE}" -I
    "${CMAKE_CURRENT_SOURCE_DIR}/tests/scan.py" "$<TARGET_FILE:binaryguard>" invalid)
  set(identity_cases files)
  if(CMAKE_SYSTEM_NAME STREQUAL "Linux")
    add_test(NAME scan.linked COMMAND "${Python3_EXECUTABLE}" -I
      "${CMAKE_CURRENT_SOURCE_DIR}/tests/scan.py" "$<TARGET_FILE:binaryguard>" linked)
    set_tests_properties(scan.linked PROPERTIES TIMEOUT 120)
    list(APPEND identity_cases compare manifest malformed)
    add_test(NAME policy.linked COMMAND "${Python3_EXECUTABLE}" -I
      "${CMAKE_CURRENT_SOURCE_DIR}/tests/policy_matrix.py" "$<TARGET_FILE:binaryguard>" native)
    set_tests_properties(policy.linked PROPERTIES TIMEOUT 120)
  endif()
  foreach(case IN LISTS identity_cases)
    add_test(NAME identity.${case} COMMAND "${Python3_EXECUTABLE}" -I
      "${CMAKE_CURRENT_SOURCE_DIR}/tests/identity.py" "$<TARGET_FILE:binaryguard>" "${case}")
  endforeach()
  add_executable(bg_sample examples/sample.cpp)
  target_link_libraries(bg_sample PRIVATE bg_options)
  add_executable(bg_tests tests/core.cpp)
  target_link_libraries(bg_tests PRIVATE BinaryGuard::core bg_options nlohmann_json::nlohmann_json)
  add_dependencies(bg_tests bg_sample)
  foreach(case IN ITEMS sha256 object invalid metadata)
    add_test(NAME core.${case} COMMAND bg_tests "${case}" "$<TARGET_FILE:bg_sample>")
  endforeach()
  foreach(case IN ITEMS version json help missing extra audit)
    add_test(NAME cli.${case} COMMAND "${CMAKE_COMMAND}"
      "-DPROGRAM=$<TARGET_FILE:binaryguard>" "-DVERSION=${PROJECT_VERSION}"
      "-DCASE=${case}" -P "${CMAKE_CURRENT_SOURCE_DIR}/tests/cli.cmake")
  endforeach()
endif()

option(BINARYGUARD_IR "Build the LLVM 18 read-only evidence pass" OFF)
if(BINARYGUARD_IR)
  find_program(BG_OPT NAMES opt opt-18 HINTS "${LLVM_TOOLS_BINARY_DIR}" NO_DEFAULT_PATH REQUIRED)
  add_library(bg_ir MODULE ir/evidence.cpp)
  target_include_directories(bg_ir SYSTEM PRIVATE ${LLVM_INCLUDE_DIRS})
  target_compile_features(bg_ir PRIVATE cxx_std_20)
  target_link_libraries(bg_ir PRIVATE LLVM)
  if(NOT LLVM_ENABLE_RTTI)
    target_compile_options(bg_ir PRIVATE -fno-rtti)
  endif()
  if(BUILD_TESTING)
    add_test(NAME ir.evidence COMMAND "${Python3_EXECUTABLE}" -I
      "${CMAKE_CURRENT_SOURCE_DIR}/tests/ir.py" "${BG_OPT}" "$<TARGET_FILE:bg_ir>"
      "${CMAKE_CURRENT_SOURCE_DIR}/tools/ir_check.py")
    set_tests_properties(ir.evidence PROPERTIES TIMEOUT 90)
  endif()
endif()
