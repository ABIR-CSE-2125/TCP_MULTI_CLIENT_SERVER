#ifndef I_CLIENT_QUEUE_HPP
#define I_CLIENT_QUEUE_HPP

#include "client_connection.hpp"

class IClientQueue
{
public:
    virtual ~IClientQueue() = default;

    virtual void push(ClientConnection &&client) = 0;
    virtual ClientConnection &front() = 0;
    virtual void pop() = 0;
    virtual bool empty() const = 0;
    virtual std::size_t size() const = 0;
};

#endif