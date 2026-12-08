#pragma once

#include "thread_pool.hpp"

void worker_fault_after_dequeue(WorkerCheckpoint checkpoint);

void worker_fault_after_active_registration(WorkerCheckpoint checkpoint);