#ifndef PRODUCTION_CLIENT_QUEUE_HPP
#define PRODUCTION_CLIENT_QUEUE_HPP

#include <queue>
#include "i_client_queue.hpp"
#include "client_connection.hpp"
class ProductionClientQueue : public IClientQueue
{
private:
    std::queue<ClientConnection> queue;

public:
    void push(ClientConnection &&client) override;
    ClientConnection &front() override;
    void pop() override;
    bool empty() const override;
    std::size_t size() const override;
};

#endif