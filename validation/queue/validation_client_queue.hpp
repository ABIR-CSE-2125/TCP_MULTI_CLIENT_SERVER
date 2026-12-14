#ifndef VALIDATION_CLIENT_QUEUE_HPP
#define VALIDATION_CLIENT_QUEUE_HPP

#include <deque>
#include <queue>
#include "i_client_queue.hpp"
#include "test_allocator.hpp"

class ValidationClientQueue : public IClientQueue
{
private:
    using ClientQueueContainer =
        std::deque<ClientConnection, TestAllocator<ClientConnection>>;
    std::queue<ClientConnection, ClientQueueContainer> queue;

public:
    ValidationClientQueue();
    void push(ClientConnection &&client) override;
    ClientConnection &front() override;
    void pop() override;
    bool empty() const override;
    std::size_t size() const override;
};

#endif // VALIDATION_CLIENT_QUEUE_HPP