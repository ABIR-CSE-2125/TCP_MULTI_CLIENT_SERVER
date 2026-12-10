#pragma once
#include <optional>
enum class TestScenario
{
    NONE,
    ACCEPT_ECONNABORTED,
    ACCEPT_FATAL_ERROR,
    WORKER_EXCEPTION_AFTER_DEQUEUE,
    WORKER_EXCEPTION_AFTER_ACTIVE_REGISTRATION,
    WORKER_EXCEPTION_BEFORE_QUEUE_INSERTION,
    WORKER_EXCEPTION_AFTER_QUEUE_INSERTION
};

std::optional<TestScenario> parse_test_scenario(int argc, char *argv[]);
