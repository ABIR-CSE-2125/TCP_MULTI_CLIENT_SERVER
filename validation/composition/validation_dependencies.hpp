#pragma once

#include "communication.hpp"
#include "../scenario/test_scenario.hpp"
#include "thread_pool.hpp"
#include "i_client_queue.hpp"

struct ValidationDependencies
{
    AcceptOperation accept_operation = nullptr;
    WorkerFaultHook fault_hook = nullptr;
    std::unique_ptr<IClientQueue> client_queue;
};

ValidationDependencies create_validation_dependencies(TestScenario scenario);