#pragma once

#include "communication.hpp"
#include "test_scenario.hpp"

struct ValidationDependencies
{
    AcceptOperation accept_operation;
    bool test_worker_exception;
};

ValidationDependencies create_validation_dependencies(TestScenario scenario);