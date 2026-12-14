#include "../composition/validation_dependencies.hpp"
#include "../scenario/test_scenario.hpp"
#include "../operation/simulated_accept.hpp"
#include "../operation/worker_fault.hpp"
#include "../queue/validation_client_queue.hpp"
#include "production_client_queue.hpp"
#include <sys/socket.h>
#include <memory>

    ValidationDependencies create_validation_dependencies(TestScenario scenario)
{
    ValidationDependencies dependencies;
    dependencies.accept_operation = &accept;
    dependencies.client_queue =
        std::make_unique<ProductionClientQueue>();

    switch (scenario)
    {
    case TestScenario::ACCEPT_ECONNABORTED:
        dependencies.accept_operation = &simulated_accept_abort_conn;
        break;

    case TestScenario::ACCEPT_FATAL_ERROR:
        dependencies.accept_operation = &simulated_accept_fatal_error;
        break;

    case TestScenario::WORKER_EXCEPTION_AFTER_DEQUEUE:
        dependencies.fault_hook = &worker_fault_after_dequeue;
        break;

    case TestScenario::WORKER_EXCEPTION_AFTER_ACTIVE_REGISTRATION:
        dependencies.fault_hook = &worker_fault_after_active_registration;
        break;
    case TestScenario::WORKER_EXCEPTION_BEFORE_QUEUE_INSERTION:
        dependencies.fault_hook = &worker_fault_before_queue_insertion;
        break;
    case TestScenario::WORKER_EXCEPTION_AFTER_QUEUE_INSERTION:
        dependencies.fault_hook = &worker_fault_after_queue_insertion;
        break;
    case TestScenario::WORKER_EXCEPTION_QUEUE_ALLOCATION_FAILURE:
        dependencies.client_queue =
            std::make_unique<ValidationClientQueue>();
        break;

    case TestScenario::NONE:
        break;
    }

    return dependencies;
}