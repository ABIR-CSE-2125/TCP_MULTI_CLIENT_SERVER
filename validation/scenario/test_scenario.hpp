#pragma once
#include <optional>
enum class TestScenario
{
    NONE,
    ACCEPT_ECONNABORTED,
    ACCEPT_FATAL_ERROR,
    WORKER_EXCEPTION_AFTER_DEQUEUE,
    WORKER_EXCEPTION_AFTER_ACTIVE_REGISTRATION
};

std::optional<TestScenario> parse_test_scenario(int argc, char *argv[]);
