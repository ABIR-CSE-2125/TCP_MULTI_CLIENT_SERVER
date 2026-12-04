#include "validation_dependencies.hpp"
#include "test_scenario.hpp"
#include "simulated_accept.hpp"
#include <sys/socket.h>

    ValidationDependencies create_validation_dependencies(TestScenario scenario)
{
    ValidationDependencies dependencies;
    dependencies.accept_operation = &accept;
    dependencies.test_worker_exception = false;

    switch (scenario)
    {
    case TestScenario::ACCEPT_ECONNABORTED:
        dependencies.accept_operation = &simulated_accept_abort_conn;
        break;

    case TestScenario::ACCEPT_FATAL_ERROR:
        dependencies.accept_operation = &simulated_accept_fatal_error;
        break;

    case TestScenario::WORKER_EXCEPTION:
        dependencies.test_worker_exception = true;
        break;

    case TestScenario::NONE:
        break;
    }

    return dependencies;
}