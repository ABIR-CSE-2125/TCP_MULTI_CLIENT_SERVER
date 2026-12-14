#pragma once

#include "thread_pool.hpp"
#include "i_client_queue.hpp"

void worker_fault_after_dequeue(WorkerCheckpoint checkpoint);

void worker_fault_after_active_registration(WorkerCheckpoint checkpoint);

void worker_fault_after_queue_insertion(WorkerCheckpoint checkpoint);
void worker_fault_before_queue_insertion(WorkerCheckpoint checkpoint);
