#include "worker_fault.hpp"

#include <stdexcept>

void worker_fault_after_dequeue(WorkerCheckpoint checkpoint)
{
    if (checkpoint == WorkerCheckpoint::AFTER_DEQUEUE)
    {
        throw std::runtime_error(
            "Injected exception after client dequeue"); 
    }
}

void worker_fault_after_active_registration(WorkerCheckpoint checkpoint)
{
    if (checkpoint == WorkerCheckpoint::AFTER_ACTIVE_REGISTRATION)
    {
        throw std::runtime_error(
            "Injected exception after active client registration");
    }
}
void worker_fault_after_queue_insertion(WorkerCheckpoint checkpoint)
{
    if (checkpoint == WorkerCheckpoint::AFTER_QUEUE_INSERTION)
    {
        throw std::runtime_error(
            "Injected exception after queue insertion");
    }
}
void worker_fault_before_queue_insertion(WorkerCheckpoint checkpoint)
{
    if (checkpoint == WorkerCheckpoint::BEFORE_QUEUE_INSERTION)
    {
        throw std::runtime_error(
            "Injected exception before queue insertion");
    }
}


