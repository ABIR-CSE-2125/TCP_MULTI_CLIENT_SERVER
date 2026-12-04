#pragma once
#include <optional>
enum class TestScenario
{
    NONE,
    ACCEPT_ECONNABORTED,
    ACCEPT_FATAL_ERROR,
    WORKER_EXCEPTION
};

std::optional<TestScenario> parse_test_scenario(int argc, char *argv[]);
