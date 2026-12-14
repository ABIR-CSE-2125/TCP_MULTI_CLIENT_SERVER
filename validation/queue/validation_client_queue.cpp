
#include "validation_client_queue.hpp"

#include <utility>

ValidationClientQueue::ValidationClientQueue()
{
    AllocationFailure::fail_next_allocation = true;
}

void ValidationClientQueue::push(ClientConnection &&client)
{
    queue.push(std::move(client));
}

void ValidationClientQueue::pop()
{
    queue.pop();
}

ClientConnection &ValidationClientQueue::front()
{
    return queue.front();
}

bool ValidationClientQueue::empty() const
{
    return queue.empty();
}

std::size_t ValidationClientQueue::size() const
{
    return queue.size();
}
