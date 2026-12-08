#pragma once

#include "communication.hpp"
#include "../scenario/test_scenario.hpp"
#include "thread_pool.hpp"

struct ValidationDependencies
{
    AcceptOperation accept_operation = nullptr;
    WorkerFaultHook fault_hook = nullptr;
};

ValidationDependencies create_validation_dependencies(TestScenario scenario);