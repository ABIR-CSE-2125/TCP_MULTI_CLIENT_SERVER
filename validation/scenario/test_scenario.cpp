#include "test_scenario.hpp"
#include <string>

std::optional<TestScenario> parse_test_scenario(int argc, char *argv[])
{
    if (argc == 1)
        return TestScenario::NONE;

    if (argc != 2)
        return std::nullopt;

    std::string argument(argv[1]);

    if (argument == "--test-accept-econnaborted")
        return TestScenario::ACCEPT_ECONNABORTED;

    if (argument == "--test-accept-fatal")
        return TestScenario::ACCEPT_FATAL_ERROR;

    if (argument == "--test-worker-failure")
        return TestScenario::WORKER_EXCEPTION;

    return std::nullopt;
}