
#include "production_client_queue.hpp"

#include <utility>

void ProductionClientQueue::push(ClientConnection &&client)
{
    queue.push(std::move(client));
}

void ProductionClientQueue::pop()
{
    queue.pop();
}

ClientConnection &ProductionClientQueue::front()
{
    return queue.front();
}

bool ProductionClientQueue::empty() const
{
    return queue.empty();
}

std::size_t ProductionClientQueue::size() const
{
    return queue.size();
}
