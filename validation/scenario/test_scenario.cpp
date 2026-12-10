#include "test_scenario.hpp"
#include <string>

std::optional<TestScenario> parse_test_scenario(int argc, char *argv[])
{
    printf("argc: %d\n", argc);
    for (int i = 0; i < argc; ++i)
    {
        printf("argv[%d]: %s\n", i, argv[i]);
    }

    if (argc == 1)
        return TestScenario::NONE;

    if (argc != 2)
        return std::nullopt;
    std::string argument(argv[1]);

    if (argument == "--test-accept-econnaborted")
        return TestScenario::ACCEPT_ECONNABORTED;

    if (argument == "--test-accept-fatal")
        return TestScenario::ACCEPT_FATAL_ERROR;

    if (argument == "--test-worker-failure=after-dequeue")
        return TestScenario::WORKER_EXCEPTION_AFTER_DEQUEUE;

    if (argument == "--test-worker-failure=after-active-registration")
        return TestScenario::WORKER_EXCEPTION_AFTER_ACTIVE_REGISTRATION;

    if (argument == "--test-worker-failure=before-queue-insertion")
        return TestScenario::WORKER_EXCEPTION_BEFORE_QUEUE_INSERTION;

    if (argument == "--test-worker-failure=after-queue-insertion")
        return TestScenario::WORKER_EXCEPTION_AFTER_QUEUE_INSERTION;

    return std::nullopt;
}